"""Preparation stays off-air and preserves cue-owned animation settings."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tdimagefx import show
from touchdesigner.extensions.ShowControlExt import ShowControlExt


class SmartStandbyTests(unittest.TestCase):
    def setUp(self):
        ext = self.ext = ShowControlExt.__new__(ShowControlExt)
        ext.model = show
        ext.document = {"cues": [dict(show.new_cue(), duration=0, fade=0) for _ in range(4)]}
        ext.engine = show.CueEngine(ext.document["cues"], ext)
        self.first, self.second, self.third, self.fourth = ext.engine.cues
        ext.engine.state = "running"
        ext.engine.selected = 1
        ext.engine.triggered.add(self.first["id"])
        ext.engine.active[self.first["id"]] = (0, 0)
        ext.tracks = {1: dict(cue=self.first, side=0, deck=Mock(), fading=False)}
        ext.prepared, ext.audio, ext.automations, ext._level_fades = {}, {}, {}, {}
        ext._auto_issue = ext._look_edit = ext._notes_go_anchor = None
        ext._preload_skips = 0
        ext.ownerComp = Mock()
        ext.ownerComp.par = SimpleNamespace(Autopreload=True, Adaptivepreload=True)
        ext.ownerComp.time.rate = 60
        ext._p = dict(Cuepage=1, Selectedcue=2, Targetfps="60").__getitem__
        ext._deck = Mock(side_effect=lambda *args: Mock())
        ext._media_ready = Mock(return_value=True)
        ext._prepare_visual_steps = Mock(side_effect=lambda item, path: iter(()))
        ext._status = Mock()
        ext._halt_deck = Mock()
        self.clock = SimpleNamespace(frame=21)
        patcher = patch('touchdesigner.extensions.ShowControlExt.absTime', self.clock, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_auto_warm_is_revocable_and_never_starts_playback(self):
        ext = self.ext
        before = copy.deepcopy(ext.document)
        ext.ownerComp.par.Autopreload = False
        ext._service_preloads()
        self.assertFalse(ext.prepared)
        ext.ownerComp.par.Autopreload = True
        ext._auto_preload()
        self.assertTrue(ext.CueLabel(1).endswith("| PREP"))
        ext._service_preloads()
        self.assertTrue(ext.CueLabel(1).endswith("| READY"))
        self.assertEqual(ext._standby_status(), "AUTO 002 READY")
        ext._deck.assert_called_once_with(1, 1)
        self.assertFalse(ext.engine.pending or ext.audio)
        self.assertEqual(ext.engine.triggered, {self.first["id"]})
        self.assertEqual(ext.engine.selected, 1)
        self.assertEqual(ext.document, before)
        ext.ownerComp.par.Autopreload = False
        ext._service_preloads()
        ext._halt_deck.assert_called_once()
        self.assertFalse(ext.prepared)
        self.assertTrue(ext.CueLabel(1).endswith("| IDLE"))

    def test_go_before_ready_claims_same_work_and_changes_to_wait(self):
        ext = self.ext
        ext._auto_preload()
        item = ext.prepared[self.second["id"]]
        ext.engine.go()
        self.assertIs(item, ext.prepared[self.second["id"]])
        self.assertNotIn("automatic", item)
        ext._service_preloads()
        self.assertTrue(ext.CueLabel(1).endswith("| WAIT"))
        self.assertTrue(ext.ready(self.second))
        ext._deck.assert_called_once()
        ext._halt_deck.assert_not_called()

    def test_note_on_previous_cue_predicts_forward_without_changing_selection(self):
        ext = self.ext
        ext.engine.selected = 0
        ext.engine.navigation_index = 1
        ext.engine.triggered.add(self.second["id"])
        ext._notes_go_anchor = self.first["id"]
        ext._service_preloads()
        self.assertEqual(ext._standby_status(), "AUTO 003 READY")
        self.assertEqual(ext.engine.selected, 0)
        self.assertEqual(ext.engine.triggered, {self.first["id"], self.second["id"]})

    def test_long_pause_does_not_use_the_standby_timeout(self):
        ext = self.ext
        with patch('touchdesigner.extensions.ShowControlExt.time.monotonic', return_value=10.) as clock:
            ext._auto_preload()
            item = ext.prepared[self.second["id"]]
            ext.engine.state = "paused"
            ext._service_preloads()
            clock.return_value = 210.
            ext._service_preloads()
            self.assertTrue(item["loading"])
            ext.engine.state = "running"
            ext._service_preloads()
        self.assertIs(ext.prepared[self.second["id"]], item)
        self.assertEqual(ext._standby_status(), "AUTO 002 READY")
        self.assertFalse(ext._auto_issue)

    def test_selection_change_and_manual_reservation_take_priority(self):
        ext = self.ext
        ext._service_preloads()
        original = ext.prepared[self.second["id"]]
        ext.engine.selected = 2
        ext._service_preloads()
        ext._halt_deck.assert_called_once_with(original)
        ext.prepare(self.fourth)
        ext._service_preloads()
        self.assertEqual(list(ext.prepared), [self.fourth["id"]])
        self.assertNotIn("automatic", ext.prepared[self.fourth["id"]])
        self.assertEqual(ext._halt_deck.call_count, 2)

    def test_auto_never_blocks_go_back_or_a_timed_go(self):
        ext = self.ext
        ext._service_preloads()
        ext.engine.navigation_index = 3
        self.assertTrue(ext.engine.go_back())
        self.assertEqual(list(ext.prepared), [self.third["id"]])
        self.assertNotIn("automatic", ext.prepared[self.third["id"]])
        self.assertFalse(ext.engine.errors)

    def test_timed_go_displaces_wrong_prediction_without_wait(self):
        ext = self.ext
        ext._service_preloads()
        ext.engine._auto_go(2, "timestamp")
        self.assertEqual(list(ext.prepared), [self.third["id"]])
        self.assertFalse(ext.engine._waiting_preparation or ext.engine.errors)

    def test_pause_stop_and_fades_do_not_schedule_background_work(self):
        ext = self.ext
        for state in ("stopped", "paused"):
            ext.engine.state = state
            ext._service_preloads()
            self.assertFalse(ext.prepared)
        ext.engine.state = "running"
        ext.tracks[1]["fading"] = True
        ext._service_preloads()
        self.assertFalse(ext.prepared)
        ext.tracks[1]["fading"] = False
        ext._service_preloads()
        self.assertTrue(ext.prepared)
        ext.engine.stop_cue(1)
        ext._service_preloads()
        self.assertFalse(ext.prepared)

    def test_no_voices_or_live_devices_and_no_skipping_control_actions(self):
        cues = self.ext.engine.cues
        self.second["enabled"] = False
        self.assertIs(show.automatic_visual(cues, 1), self.third)
        for kind in ("wait", "audio", "stop", "blackout", "parameters"):
            self.third["kind"] = kind
            self.assertIsNone(show.automatic_visual(cues, 1))
        self.third.update(kind="visual", movie_audio=True)
        self.assertIsNone(show.automatic_visual(cues, 1))
        self.third["movie_audio"] = False
        for name, key in (("ink_brush_flow", "Dancesource"), ("dance_puppet", "Sourcemode")):
            branch = {"modules": {name: {key: "live"}}}
            self.third["look"] = {"branches": {"a_effects": branch}}
            self.assertIsNone(show.automatic_visual(cues, 1))

    def test_failed_speculation_releases_slot_no_retry_loop_manual_retry_allowed(self):
        ext = self.ext
        def broken():
            raise ValueError("bad media")
            yield
        ext._prepare_visual_steps.side_effect = lambda *args: broken()
        ext._service_preloads()
        ext._service_preloads()
        self.assertFalse(ext.prepared or ext.engine.errors)
        self.assertTrue(ext.CueLabel(1).endswith("| ERROR"))
        self.assertIn("bad media", ext._standby_status())
        ext._deck.assert_called_once()
        ext._prepare_visual_steps.side_effect = lambda *args: iter(())
        ext.prepare(self.second)
        ext._service_preloads()
        self.assertTrue(ext.CueLabel(1).endswith("| READY"))

    def test_adaptive_budget_reserves_headroom_and_makes_progress(self):
        budget = show.preload_budget_ms
        self.assertEqual(budget(60, 7, 0, background=True), 2)
        self.assertEqual(budget(60, 7, 0, background=False), 4)
        self.assertLess(budget(60, 14, 0, background=True), 1)
        self.assertEqual(budget(60, 5, 1, background=True), 0)
        self.assertEqual(budget(60, 20, 0, background=False), .5)
        self.assertEqual(budget(60, None, 0, background=True), 1)
        ext = self.ext
        ext.ownerComp.op.return_value.__getitem__ = Mock(side_effect={"msec":[19], "dropped_frames":[1]}.__getitem__)
        self.assertEqual(ext._preload_budget(True), 0)
        for _ in range(3):
            ext._service_preloads()
            self.assertTrue(ext.prepared[self.second["id"]]["loading"])
        ext._service_preloads()
        self.assertTrue(ext.ready(self.second))
        ext.ownerComp.par.Adaptivepreload = False
        self.assertEqual(ext._preload_budget(True), 4)


class PreloadTests(unittest.TestCase):
    def setUp(self):
        self.ext = ShowControlExt.__new__(ShowControlExt)
        self.ext.model = show
        self.ext.prepared = {}
        self.ext.tracks = {}
        self.ext.audio = {}
        self.ext.automations = {}
        self.ext.ownerComp = Mock()
        self.ext._status = Mock()
        self.ext._release_audio = Mock()
        self.ext._halt_deck = Mock()

    def test_ready_rejects_incomplete_and_failed_preparation(self):
        cue = show.new_cue()
        self.ext._media_ready = Mock(return_value=True)
        self.ext.prepared[cue['id']] = {'loading': True}
        self.assertFalse(self.ext.ready(cue))
        self.ext._media_ready.assert_not_called()
        self.ext.prepared[cue['id']] = {'loading': False, 'error': 'broken shader'}
        with self.assertRaisesRegex(ValueError, 'broken shader'):
            self.ext.ready(cue)

    def test_prepare_does_not_apply_or_publish_standby_synchronously(self):
        cue = show.new_cue()
        deck = Mock()
        self.ext._deck = Mock(return_value=deck)
        self.ext._media_path = Mock(return_value='')
        self.ext._apply_look_steps = Mock()
        self.ext._prepare(cue)
        self.assertFalse(deck.allowCooking)
        self.ext._apply_look_steps.assert_not_called()
        self.assertTrue(self.ext.prepared[cue['id']]['loading'])
        self.assertEqual(self.ext.ownerComp.op.return_value.par.top, 'black')

    def test_replaced_standby_is_never_started_with_default_parameters(self):
        cue = show.new_cue()
        self.ext.prepared[cue['id']] = {'deck_id': 123, 'deck': SimpleNamespace(id=456)}
        with self.assertRaisesRegex(ValueError, 'replaced'):
            self.ext.ready(cue)

    def test_preparation_error_does_not_stop_current_track(self):
        def broken():
            yield
            raise ValueError('cannot decode')
        cue = show.new_cue()
        live = {'cue': show.new_cue(), 'deck': Mock()}
        self.ext.tracks[1] = live
        item = {'cue': cue, 'steps': broken(), 'loading': True, 'deck': Mock()}
        self.ext.prepared[cue['id']] = item
        with patch('touchdesigner.extensions.ShowControlExt.absTime', SimpleNamespace(frame=5), create=True):
            self.ext._service_preloads()
        self.assertEqual(item['error'], 'cannot decode')
        self.assertIs(self.ext.tracks[1], live)
        self.ext._halt_deck.assert_called_once_with(item)

    def test_decoder_and_warmup_do_not_busy_poll_in_one_service_call(self):
        def steps():
            yield

        for marker in ('decode_frame', 'warm_frame'):
            clock = SimpleNamespace(frame=10)
            with self.subTest(marker=marker), patch(
                'touchdesigner.extensions.ShowControlExt.absTime', clock, create=True
            ):
                cue = show.new_cue()
                item = {'cue': cue, 'steps': steps(), 'loading': True, marker: 10}
                self.ext.prepared = {cue['id']: item}
                self.ext._service_preloads()
                self.assertTrue(item['loading'])
                clock.frame += 1
                self.ext._service_preloads()
                self.assertFalse(item['loading'])

    def test_saved_time_scale_is_used_for_cue_animation(self):
        module = SimpleNamespace(par=SimpleNamespace(Manualtime=0, Timescale=Mock()))
        module.par.Timescale.eval.return_value = .25
        deck = Mock()
        deck.op.return_value = module
        deck.fetch.return_value = {}
        cue = dict(show.new_cue(), fade=0)
        self.ext.ownerComp.par = {}
        self.ext.tracks[1] = {'cue': cue, 'deck': deck, 'started': 2, 'side': 0}
        self.ext.tick(6)
        self.assertEqual(module.par.Manualtime, 1)
        module.par.Timescale.eval.return_value = 0
        self.ext.tick(8)
        self.assertEqual(module.par.Manualtime, 0)
        module.par.Timescale.eval.return_value = -.5
        self.ext.tick(8)
        self.assertEqual(module.par.Manualtime, -3)
        deck.fetch.return_value = {name: {'time': 23.5, 'running': True}
                                   for name in (*show.MODULES, 'fx_rack')}
        self.ext.tick(8)
        self.assertEqual(module.par.Manualtime, 20.5)
        for clock in deck.fetch.return_value.values():
            clock['running'] = False
        self.ext.tick(20)
        self.assertEqual(module.par.Manualtime, 23.5)


if __name__ == '__main__':
    unittest.main()
