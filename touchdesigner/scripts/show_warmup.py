"""Stopped-only, sequential visual preparation. Never reserve a transport deck."""

import math
import time


SETTINGS = ('Showfile', 'Routingmode', 'Renderwidth', 'Renderheight',
            'Panoramaoverlap', 'Cuemediafit', 'Cuewarmframes')
DECK = 'warmup_deck'
SLOW_SECONDS = 1.0


def _off_air(show, ext):
    if ext.engine.state != 'stopped' or ext.engine.pending or ext.engine.active or ext.tracks or ext.audio:
        raise ValueError('Stop All before warming the show')
    if ext._look_edit is not None:
        raise ValueError('Finish or cancel the look draft first')
    if any(item.get('loading') for item in ext.prepared.values()):
        raise ValueError('Wait for the current preload to finish')
    if ext._rehearsal is not None or show.fetch('imagefx_readiness_sample', None, search=False):
        raise ValueError('Finish the rehearsal log or performance sample first')
    if show.fetch('imagefx_export_job', None, search=False):
        raise ValueError('Finish or cancel the export first')
    wall = show.parent().op('wall_output')
    if show.par.Audioenabled or not show.par.Masterblackout or wall is None or not wall.par.Blackout:
        raise ValueError('Turn audio OFF and both Master and Wall Blackout ON')
    if any(w is not None and w.isOpen for w in show.op('show_output_mode').module.windows(show)):
        raise ValueError('Close all audience and wall output windows first')


def _gpu_mb(show):
    try:
        perf = show.op('readiness_performance')
        perf.cook(force=True)
        value = float(perf['gpu_mem_used'][0])
        return value if math.isfinite(value) and value >= 0 else None
    except Exception:
        return None  # Optional telemetry must not fail a visual.


def _mb(value):
    return 'N/A' if value is None else str(round(value))


class Warmup:
    def __init__(self, show):
        self.show = show
        self.ext = show.ext.ShowControlExt
        if self.ext.WarmupActive():
            raise ValueError('Warm-Up already in progress')
        _off_air(show, self.ext)
        self.cues = self.ext.document['cues']
        if not self.cues:
            raise ValueError('Load or add cues first')
        if show.op(DECK) is not None:
            raise ValueError('Warm-up deck name already in use')
        self.settings = self._settings()
        self.index = 0
        self.deck = self.item = self.peak = None
        self.counts = dict(PASS=0, SLOW=0, ERROR=0, SKIP=0)
        self.table = show.op('warmup_report')
        self.table.clear()
        self.table.appendRow(['Cue', 'Title', 'Result', 'Prep ms', 'Frames', 'Canvas', 'Peak GPU MB', 'Detail'])
        self.started = time.monotonic()
        show.par.Warmupstatus = 'Starting | {} cues | off-air'.format(len(self.cues))

    def _settings(self):
        return tuple(self.ext._p(key) for key in SETTINGS)

    def _release(self):
        self.item = None
        if self.deck is not None:
            if self.deck.valid:
                self.deck.destroy()
            self.deck = None

    def _row(self, result, detail=''):
        cue = self.cues[self.index]
        ms, frames, size = '—', 0, '—'
        if self.item is not None:
            ms = round((time.monotonic() - self.item['prepare_started']) * 1000)
            frames = self.item.get('warm_count', 0)
            if frames:
                top = self.deck.op('out1_image')
                size = '{}x{}'.format(top.width, top.height)
            if result == 'PASS' and ms >= SLOW_SECONDS * 1000:
                result = 'SLOW'
        self.table.appendRow(['{:03d}'.format(self.index+1), cue['name'], result, ms, frames,
                              size, _mb(self.item.get('peak') if self.item else None),
                              ' '.join(detail.split())[:350]])
        self.counts[result] += 1
        self.index += 1
        self.item = None

    def _begin(self, cue):
        if not cue['enabled'] or cue['kind'] != 'visual':
            self._row('SKIP', 'Disabled' if not cue['enabled'] else cue['kind'])
            return
        # Use the same device policy as Smart Auto-Preload, including nested
        # A/B workflows. Movie audio is suppressed only on the private copy.
        silent = dict(cue, movie_audio=False)
        if self.ext.model.automatic_visual([silent], 0) is None:
            self._row('SKIP', 'Live device or unsupported look; check manually')
            return
        self.item = dict(cue=silent, prepare_started=time.monotonic(), movie=None)
        path = self.ext._media_path(silent)
        if self.deck is None:
            try:
                self.deck = self.ext._new_deck(DECK)
            except Exception:
                partial = self.show.op(DECK)
                if partial is not None and partial.fetch('imagefx_show_runtime', False, search=False):
                    self.deck = partial
                raise
            # Count one-time deck allocation in the total, not against cue 1.
            self.item['prepare_started'] = time.monotonic()
        self.deck.allowCooking = False
        self.item['deck'] = self.deck
        self.item['steps'] = self.ext._prepare_visual_steps(self.item, path)

    def _advance(self):
        cue = self.cues[self.index]
        if self.item is None:
            self.show.par.Warmupstatus = '{}/{} | {} | {} errors'.format(
                self.index+1, len(self.cues), cue['name'][:48], self.counts['ERROR'])
            self._begin(cue)
            if self.item is None:
                return
        peak = _gpu_mb(self.show)
        if peak is not None:
            self.peak = max(self.peak or 0, peak)
            self.item['peak'] = max(self.item.get('peak', 0), peak)
        try:
            self.ext._advance_preload(self.item, time.perf_counter() + .004)
        except StopIteration:
            top = self.deck.op('out1_image')
            expected = (int(self.deck.par.Customwidth), int(self.deck.par.Customheight))
            if (top.width, top.height) != expected:
                raise ValueError('Expected {}x{}; check output resolution and license'.format(*expected))
            # Disabling a COMP can immediately replace TOP dimensions with
            # TD's 128x128 placeholder. Read the live canvas before doing so.
            self._row('PASS', 'Picture only; movie audio not tested' if cue['movie_audio'] else '')
            self.deck.allowCooking = False

    def step(self):
        try:
            _off_air(self.show, self.ext)
            if self.cues is not self.ext.document['cues'] or self._settings() != self.settings:
                raise ValueError('Show or render settings changed; run again')
            try:
                self._advance()
            except Exception as exc:
                # Never give the next cue a failed decoder or partial setup.
                self._row('ERROR', str(exc))
                self._release()
            if self.index == len(self.cues):
                self._finish('Complete')
        except Exception as exc:
            self._finish('Interrupted: ' + str(exc)[:180])

    def cancel(self):
        self._finish('Cancelled')

    def _finish(self, reason):
        try:
            self._release()
        finally:
            self.ext._warmup = None
        status = ('{} {}/{} | {PASS} OK, {SLOW} slow, {ERROR} errors, {SKIP} skipped'
                  ' | {:.1f}s | peak GPU {} MB').format(
                      reason, self.index, len(self.cues), time.monotonic()-self.started,
                      _mb(self.peak), **self.counts)
        self.show.par.Warmupstatus = status
        self.table.appendRow(['Summary', '', reason, '', '', '', _mb(self.peak), status])


def on_pulse(show, name):
    ext = show.ext.ShowControlExt
    try:
        if name == 'Warmupshow':
            if not ext.WarmupActive():
                ext._warmup = Warmup(show)
        elif name == 'Warmupcancel' and ext.WarmupActive():
            ext._warmup.cancel()
        elif name == 'Warmupreport':
            report = show.op('warmup_report')
            if not report.numRows:
                raise ValueError('Run Warm Up Entire Show first')
            report.openViewer()
    except Exception as exc:
        show.par.Warmupstatus = str(exc)[:300]
