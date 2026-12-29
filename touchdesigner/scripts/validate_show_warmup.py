"""Validate full-show warm-up in an isolated TD copy. No GO, outputs, saves or camera.

In a freshly opened, disarmed library use runpy.run_path(script)['start']().
The audit runs over real frames and writes only build/show-warmup/validation.json.
"""
import copy
import json
from pathlib import Path
import runpy
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / 'build/show-warmup/validation.json'


class Audit:
    def __init__(self, samples, report):
        import td
        self.td = td
        self.report = report
        self.media = samples / 'Map'
        self.original = td.op('/project1/imagefx_demo/show_control')
        safe = runpy.run_path(str(ROOT / 'touchdesigner/scripts/validate_show_readiness.py'))
        safe['_require_safe_session'](self.original)
        ext = self.original.ext.ShowControlExt
        assert ext._rehearsal is None, 'Finish the rehearsal log first'
        assert td.op('/project1/warmup_qa') is None
        self.before = self.original.op('show_data').text
        self.checks, self.rows, self.canvases = [], [], {}
        self.host = td.op('/project1').create(td.baseCOMP, 'warmup_qa')
        try:
            self.wall = self.host.copy(self.original.parent().op('wall_output'), name='wall_output')
            self.show = self.host.copy(self.original, name='show_control')
            self.show.initializeExtensions()
            self.steps = self.cases()
            self.deadline = time.monotonic() + 150
            self.schedule(8)
        except Exception:
            self.host.destroy()
            raise

    def schedule(self, frames=1):
        self.td.run('args[0].advance()', self, delayFrames=frames)

    def advance(self):
        try:
            assert time.monotonic() < self.deadline, 'Warm-up validation timed out'
            next(self.steps)
        except StopIteration:
            self.finish()
        except Exception:
            self.finish(traceback.format_exc())
        else:
            self.schedule()

    def check(self, label, flag):
        assert flag, label
        self.checks.append(label)

    def cases(self):
        show = self.show
        ext = show.ext.ShowControlExt
        table = show.op('warmup_report')
        self.check('idle at startup', not ext.WarmupActive() and table.numRows == 0
                   and show.par.Warmupstatus.readOnly and show.op('warmup_deck') is None)
        show.op('inspector_navigation').par.Section = 'Pre-Show Check'
        yield
        self.check('Pre-Show Check controls', all(
            show.par[key].page.name == 'Pre-Show Check' for key in
            ('Warmupshow', 'Warmupcancel', 'Warmupreport', 'Warmupstatus')))
        show.par.Renderwidth, show.par.Renderheight = 1920, 1080
        show.par.Panoramaoverlap = 0
        show.par.Cuewarmframes = 3
        picture = self.media / 'Trillium.jpg'
        movie = self.media / 'Nature/Movie.1.mp4'
        assert picture.is_file() and movie.is_file(), 'TD sample media missing'
        new = ext.model.new_cue
        ink = 'ink_dream_flow'
        look = dict(toggles={ext.model.MODULE_TOGGLES[ink]: True},
                    modules={ink: dict(Seed=143, Glitterenabled=True, Glitterdensity=.7)})
        cues = [
            dict(new(), name='Still', source=str(picture), follow='continue'),
            dict(new(), name='Silent movie', source=str(movie), movie_audio=True, media_in=.1),
            dict(new(), name='Missing', source=str(ROOT / 'build/show-warmup/no-such-8c2a.mov')),
            dict(new(), name='Panoramic ink', projection='panoramic', look=look),
            dict(new(), name='Blackout', kind='blackout'),
            dict(new(), name='Disabled', enabled=False),
            dict(new(), name='Live', look={'modules': {'dance_puppet': {'Sourcemode': 'live'}}}),
        ]
        ext._replace_cues(cues)
        ext.SelectCue(1)
        ext.Preload()
        key = cues[0]['id']
        while ext.prepared[key]['loading']:
            yield
        standby = ext.prepared[key]
        self.check('initial standby ready', ext.ready(cues[0]))
        ext.SelectCue(4)
        show.par.Cuename = 'Unapplied title'
        original, dat = copy.deepcopy(ext.document), show.op('show_data').text
        show.par.Warmupshow.pulse()
        yield
        while ext.WarmupActive() and show.op('warmup_deck') is None:
            yield
        self.check('private deck', ext.WarmupActive() and show.op('warmup_deck') != standby['deck'])
        show.par.Warmupcancel.pulse()
        yield
        self.check('cancel leaves standby', not ext.WarmupActive() and show.op('warmup_deck') is None
                   and 'Cancelled' in show.par.Warmupstatus.eval() and ext.prepared[key] is standby)
        show.par.Warmupshow.pulse()
        yield
        self.check('restart', ext.WarmupActive())
        sampled = set()
        while ext.WarmupActive():
            job = ext._warmup
            if job.item and job.item.get('warm_count') and job.index not in sampled:
                top = job.deck.op('out1_image')
                pixels = top.numpyArray(delayed=False)
                self.check('rendered cue ' + str(job.index + 1), pixels is not None
                           and float(pixels[:, :, :3].std()) > .001)
                self.canvases[job.index+1] = '{}x{}'.format(pixels.shape[1], pixels.shape[0])
                sampled.add(job.index)
            assert not ext.audio and not ext.engine.triggered and not ext.tracks
            assert show.par.Masterblackout and self.wall.par.Blackout and not show.par.Audioenabled
            assert not any(w is not None and w.isOpen for w in show.op('show_output_mode').module.windows(show))
            yield
        self.rows = [[cell.val for cell in row] for row in table.rows()]
        self.check('complete report', len(self.rows) == len(cues)+2 and 'Complete' in self.rows[-1][2])
        self.check('all visuals rendered', sampled == {0, 1, 3} and all(
            self.rows[i][2] in ('PASS', 'SLOW') and self.rows[i][4] == '3' for i in (1, 2, 4)))
        self.check('report matches live pixels', all(self.rows[i][5] == size for i, size in self.canvases.items()))
        self.check('silent movie and panorama', 'Picture only' in self.rows[2][-1]
                   and self.rows[2][5] == '1920x1080' and self.rows[4][5] == '5760x1080')
        self.check('errors isolated', self.rows[3][2] == 'ERROR' and 'Missing media' in self.rows[3][-1]
                   and not ext.engine.errors and all(self.rows[i][2] == 'SKIP' for i in (5, 6, 7)))
        self.check('no transport changes', ext.engine.state == 'stopped' and not ext.engine.triggered
                   and not ext.engine.pending and not ext.tracks and not ext.audio and ext.prepared[key] is standby
                   and ext.ready(cues[0]) and show.op('warmup_deck') is None)
        self.check('selection, draft and cues intact', int(show.par.Selectedcue) == 4
                   and show.par.Cuename.eval() == 'Unapplied title' and ext.document == original
                   and dat == show.op('show_data').text)
        self.check('no operator errors', not show.errors(recurse=True))

    def finish(self, error=None):
        try:
            self.host.destroy()
        finally:
            unchanged = self.original.op('show_data').text == self.before
            result = dict(ok=not error and unchanged, original_unchanged=unchanged, checks=self.checks,
                          rows=self.rows, live_canvases=self.canvases, error=error,
                          hardware_outputs_tested=False, audio_auditioned=False)
            self.report.parent.mkdir(parents=True, exist_ok=True)
            self.report.write_text(json.dumps(result, indent=2), encoding='utf-8')
            print('Warm-Up:', result['ok'], self.report)


def start(samples=None, report=REPORT):
    import td
    return Audit(Path(samples or td.app.samplesFolder), Path(report))
