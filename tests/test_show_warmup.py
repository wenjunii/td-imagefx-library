"""Off-air visual pass: real scheduling and preload generator, mocked TD operators."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tdimagefx import show
from touchdesigner.extensions.ShowControlExt import ShowControlExt
from touchdesigner.scripts import show_readiness, show_warmup, show_rehearsal
from touchdesigner.scripts import show_output_mode, show_review_export, wall_output_controller
from touchdesigner.scripts import validate_deferred_controls, validate_live_suite, validate_show_readiness


def cue(**kwargs):
    return dict(show.new_cue(), **kwargs)


class WarmupTests(unittest.TestCase):
    def setUp(self):
        ext = self.ext = ShowControlExt.__new__(ShowControlExt)
        ext.model = show
        ext.document = {'cues': [cue(name='First'), cue(name='Second')]}
        ext.engine = show.CueEngine(ext.document['cues'], ext)
        ext.engine.selected = 1
        ext.tracks, ext.audio, ext.automations, ext._level_fades = {}, {}, {}, {}
        ext._look_edit = ext._rehearsal = ext._warmup = None
        self.standby = dict(loading=False, deck=Mock())
        ext.prepared = {ext.document['cues'][0]['id']: self.standby}
        self.owner = ext.ownerComp = Mock()
        self.owner.fetch.return_value = None
        self.owner.ext.ShowControlExt = ext
        self.owner.WarmupActive = ext.WarmupActive
        self.owner.par = SimpleNamespace(Audioenabled=False, Masterblackout=True,
                                         Cuewarmframes=Mock(eval=lambda: 3))
        self.wall = self.owner.parent.return_value.op.return_value
        self.wall.par.Blackout = True
        self.window = SimpleNamespace(isOpen=False)
        self.rows = []
        self.table = Mock(appendRow=self.rows.append, clear=self.rows.clear)
        self.gpu = {'gpu_mem_used': [512]}
        perf = type('Performance', (), {'cook': Mock(), '__getitem__': lambda _, key: self.gpu.get(key)})()
        mode = SimpleNamespace(module=SimpleNamespace(windows=lambda _: [self.window]))
        self.nodes = {'warmup_report': self.table, 'readiness_performance': perf, 'show_output_mode': mode,
                      'show_warmup': SimpleNamespace(module=show_warmup)}
        self.owner.op.side_effect = self.nodes.get
        self.deck = Mock(valid=True)
        self.top = self.deck.op.return_value
        self.top.width, self.top.height = 5760, 1080
        self.deck.par.Customwidth, self.deck.par.Customheight = 5760, 1080
        self.deck.errors.return_value = ''
        self.values = dict.fromkeys(show_warmup.SETTINGS, 0)
        ext._p = self.values.get
        ext._new_deck = Mock(return_value=self.deck)
        ext._deck = Mock(side_effect=AssertionError('touched playback deck'))
        ext._apply_look_steps = Mock(return_value=())
        ext._load_deck_media = Mock(return_value=None)
        ext._set_deck_resolution = Mock()
        ext._look_readers = Mock(return_value=[])
        ext._media_ready = Mock(return_value=True)
        ext._media_path = Mock(side_effect=lambda c: c['source'])
        ext._connect_audio = Mock(side_effect=AssertionError('connected audio'))
        ext.Refresh = Mock()
        self.clock = SimpleNamespace(frame=1)
        patcher = patch('touchdesigner.extensions.ShowControlExt.absTime', self.clock, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def pulse(self, name='Warmupshow'):
        show_readiness.on_pulse(self.owner, name)

    def finish(self):
        for _ in range(80):
            if not self.ext.WarmupActive():
                return
            self.clock.frame += 1
            self.ext.Tick()
        self.fail('warm-up did not finish')

    def test_sequential_silent_visits_preserve_ready_standby_selection_and_document(self):
        def record(row):
            # TouchDesigner can expose a 128x128 fallback after allowCooking is cleared.
            if row[2] in ('PASS', 'SLOW') and not self.deck.allowCooking:
                raise AssertionError('measured after disabling the deck')
            self.rows.append(row)
        self.table.appendRow = record
        self.ext.document['cues'][0].update(movie_audio=True, source='clip.mov', follow='continue')
        before = copy.deepcopy(self.ext.document)
        self.pulse()
        self.assertTrue(self.ext.WarmupActive())
        self.finish()
        self.ext._new_deck.assert_called_once_with('warmup_deck')
        self.assertEqual([row[2] for row in self.rows[1:-1]], ['PASS', 'PASS'])
        self.assertEqual(self.rows[1][4:7], [3, '5760x1080', '512'])
        self.assertIn('Picture only', self.rows[1][-1])
        self.assertEqual(self.top.cook.call_count, 6)
        self.ext._connect_audio.assert_not_called()
        self.deck.destroy.assert_called_once()
        self.assertEqual(self.ext.document, before)
        self.assertIs(self.ext.prepared[before['cues'][0]['id']], self.standby)
        self.assertEqual(self.ext.engine.selected, 1)
        self.assertFalse(self.ext.engine.triggered or self.ext.engine.pending or self.ext.engine.errors)
        self.assertEqual(self.ext.engine.state, 'stopped')

    def test_visual_only_and_live_branch_policy(self):
        self.ext.document['cues'] = [cue(kind=k) for k in ('audio', 'parameters', 'wait', 'stop', 'blackout')]
        self.ext.document['cues'] += [cue(enabled=False),
            cue(look={'modules': {'dance_puppet': {'Sourcemode': 'live'}}}),
            cue(look={'branches': {'b_effects': {'modules': {'ink_brush_flow': {'Dancesource': 'live'}}}}})]
        self.pulse()
        self.finish()
        self.assertEqual([row[2] for row in self.rows[1:-1]], ['SKIP'] * 8)
        self.ext._media_path.assert_not_called()
        self.ext._new_deck.assert_not_called()

    def test_failure_and_timeout_do_not_stop_later_rows(self):
        self.ext.document['cues'] = [cue() for _ in range(4)]
        self.ext._media_path.side_effect = [ValueError('Missing media'), '', '', '']
        self.ext._media_ready.side_effect = [False, ValueError('bad decoder'), True]
        self.pulse()
        self.ext.Tick()
        self.ext.Tick()
        self.ext._warmup.item['prepare_started'] -= 91
        self.finish()
        self.assertEqual([row[2] for row in self.rows[1:-1]], ['ERROR']*3 + ['PASS'])
        self.assertIn('timed out', self.rows[2][-1])
        self.assertIn('bad decoder', self.rows[3][-1])
        self.assertFalse(self.ext.engine.errors)
        self.assertEqual(self.deck.destroy.call_count, 3)

    def test_slow_time_and_unavailable_gpu_are_not_decode_errors(self):
        self.gpu['gpu_mem_used'] = [float('nan')]
        self.pulse()
        self.ext.Tick()
        self.ext._warmup.item['prepare_started'] -= 1.2
        self.finish()
        self.assertEqual(self.rows[1][2], 'SLOW')
        self.assertEqual(self.rows[1][6], 'N/A')
        self.assertIn('1 slow', self.owner.par.Warmupstatus)

    def test_lower_resolution_does_not_pass_a_panorama(self):
        self.top.width = 1920
        self.pulse()
        self.finish()
        self.assertEqual(self.rows[1][2], 'ERROR')
        self.assertIn('Expected 5760x1080', self.rows[1][-1])

    def test_allocation_failure_cleans_only_owned_partial_deck(self):
        self.deck.fetch.return_value = True
        def fail(_):
            self.nodes['warmup_deck'] = self.deck
            raise ValueError('allocation failed')
        self.ext._new_deck.side_effect = fail
        self.pulse()
        self.ext.Tick()
        self.deck.destroy.assert_called_once()
        self.assertEqual(self.rows[1][2], 'ERROR')
        self.standby['deck'].destroy.assert_not_called()

    def test_requires_stopped_disarmed_idle_show(self):
        for obj, name, value in (
            (self.owner.par, 'Audioenabled', True), (self.owner.par, 'Masterblackout', False),
            (self.wall.par, 'Blackout', False), (self.window, 'isOpen', True),
            (self.ext, '_look_edit', {}), (self.ext, '_rehearsal', object()),
            (self.ext.engine, 'state', 'paused'), (self.ext.engine, 'state', 'running'),
            (self.ext, 'prepared', {'busy': {'loading': True}}),
        ):
            with self.subTest(name=name), patch.object(obj, name, value):
                self.pulse()
                self.assertFalse(self.ext.WarmupActive())
        for key in ('imagefx_readiness_sample', 'imagefx_export_job'):
            self.owner.fetch.side_effect = lambda k, *args, **kwargs: k == key
            self.pulse()
            self.assertFalse(self.ext.WarmupActive())
        self.assertEqual(self.rows, [])
        self.ext._new_deck.assert_not_called()

    def test_cancel_keeps_partial_report_and_can_restart(self):
        self.pulse()
        current = self.ext._warmup
        self.pulse()
        self.assertIs(current, self.ext._warmup)
        self.ext.Tick()
        self.pulse('Warmupcancel')
        self.assertFalse(self.ext.WarmupActive())
        self.assertEqual(self.rows[-1][2], 'Cancelled')
        self.deck.destroy.assert_called_once()
        self.table.numRows = len(self.rows)
        self.pulse('Warmupreport')
        self.table.openViewer.assert_called_once()
        self.pulse()
        self.finish()
        self.assertIn('Complete 2/2', self.owner.par.Warmupstatus)

    def test_safety_rechecked_during_decode(self):
        self.ext._media_ready.return_value = False
        self.pulse()
        self.ext.Tick()
        self.window.isOpen = True
        self.ext.Tick()
        self.assertFalse(self.ext.WarmupActive())
        self.assertIn('Interrupted', self.owner.par.Warmupstatus)
        self.assertTrue(self.window.isOpen)
        self.deck.destroy.assert_called_once()

    def test_settings_change_interrupts_without_reverting_user_change(self):
        self.pulse()
        self.ext.Tick()
        self.values['Renderwidth'] = 2048
        self.ext.Tick()
        self.assertFalse(self.ext.WarmupActive())
        self.assertIn('settings changed', self.owner.par.Warmupstatus)
        self.assertEqual(self.values['Renderwidth'], 2048)

    def test_transport_interlock_stop_all_still_works(self):
        self.pulse()
        self.ext.Tick()
        for command in (self.ext.Go, self.ext.GoBack, self.ext.RecallLook, self.ext.LoadShow,
                        lambda: self.ext.prepare(self.ext.engine.cues[0])):
            with self.assertRaisesRegex(ValueError, 'Cancel Warm-Up'):
                command()
        self.ext.engine.stop = Mock()
        self.ext.Stopall()
        self.ext.engine.stop.assert_called_once()
        self.assertFalse(self.ext.WarmupActive())
        self.deck.destroy.assert_called_once()

    def test_native_validators_refuse_a_stopped_but_warming_show(self):
        self.pulse()
        job = self.ext._warmup
        demo = Mock()
        demo.op.side_effect = {'show_control': self.owner, 'wall_output': self.wall}.get
        with self.assertRaisesRegex(RuntimeError, 'Warm Up Entire Show'):
            validate_show_readiness._require_safe_session(self.owner)
        for runner in (validate_live_suite, validate_deferred_controls):
            with self.subTest(runner=runner.__name__), patch.object(runner, 'op', return_value=demo, create=True):
                with self.assertRaisesRegex(RuntimeError, 'Warm Up Entire Show'):
                    runner.validate()
        demo.store.assert_not_called()
        self.assertIs(self.ext._warmup, job)
        self.assertTrue(self.ext.WarmupActive())

    def test_cannot_open_outputs_or_start_capture_during_pass(self):
        self.pulse()
        self.assertFalse(show_output_mode.on_pulse(self.owner, 'Openoutput'))
        self.assertIn('Warm-Up', self.owner.par.Outputstatus)
        with patch.object(wall_output_controller, '_show', return_value=self.owner):
            wall_output_controller.action(self.wall, 'Openwall')
        self.assertIn('Warm-Up', self.wall.par.Status)
        for fn in (show_readiness.sample_start, show_rehearsal.start, show_review_export.start_export):
            with patch.dict('sys.modules', {'td': SimpleNamespace()}), self.assertRaisesRegex(ValueError, 'Warm-Up'):
                fn(self.owner)
