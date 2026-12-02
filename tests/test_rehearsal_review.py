"""Rehearsal Review consumes real logger-shaped data without opening a show."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tdimagefx.errors import ValidationError
from tdimagefx.rehearsal import RehearsalLog
from tdimagefx.rehearsal_review import load_rehearsal_review, review_rehearsal
from tdimagefx.show import new_cue
from tools import review_rehearsal as cli


class RehearsalReviewTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.history = RehearsalLog(60, clock=lambda: self.now)
        self.frame = 0

    def cue(self, number, *, start=True, **values):
        cue = dict(new_cue(), **values)
        self.history.event('request', cue, number - 1, 'go')
        if start:
            self.history.event('started', cue, number - 1)
        return cue

    def sample(self, ms, drops, *cues, transition=(), rendered=()):
        self.frame += 1
        self.history.sample(self.frame, ms, drops, 567, [cue['id'] for cue in cues],
                            [cue['id'] for cue in transition], [cue['id'] for cue in rendered])

    def saved(self):
        self.history.freeze('operator_stop')
        return self.history.report()

    @staticmethod
    def write(path, report):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report), encoding='utf-8')
        return path

    def test_planned_wait_is_context_not_a_slow_cue_finding(self):
        cue = self.cue(3, start=False, prewait=4)
        self.sample(7, 0)
        self.now = 5.25  # Model a planned wait plus a pause, not a decoder stopwatch.
        self.history.event('started', cue, 2)
        self.sample(6, 0, cue, rendered=(cue,))
        out = review_rehearsal(self.saved())
        self.assertEqual(out['hotspots'], [])
        row, = out['launch_timing']
        self.assertEqual((row['cue_number'], row['configured_prewait_s'], row['request_to_first_render_ms']),
                         (3, 4, 5250))

    def test_logs_keep_overlapping_phase_samples_out_of_overall_totals(self):
        first = self.cue(1)
        second = self.cue(2)
        row = self.history.started[second['id']]
        row.from_cue, row.transition_type = 1, 'crossfade'
        self.sample(40, 3, first, second, transition=(second,))
        out = review_rehearsal(self.saved())
        self.assertEqual(out['playback']['timeline_drops'], 3)
        self.assertEqual(out['playback']['sampled_frames'], 1)
        self.assertEqual(out['hotspot_count'], 2)
        crossfade = next(row for row in out['hotspots'] if row['cue_number'] == 2)
        self.assertEqual(crossfade['from_cue'], 1)
        self.assertEqual(crossfade['transition_type'], 'crossfade')
        self.assertEqual(crossfade['phases']['transition']['timeline_drops'], 3)
        self.assertEqual(crossfade['phases']['playing']['timeline_drops'], 3)

    def test_errors_then_drops_then_budget_misses_rank_first(self):
        budget = self.cue(1)
        dropped = self.cue(2)
        failed = self.cue(3, start=False)
        self.history.event('error', failed, 2, 'prepare')
        self.sample(80, 0, budget)
        self.sample(9, 2, dropped)
        out = review_rehearsal(self.saved())
        self.assertEqual([row['cue_number'] for row in out['hotspots']], [3, 2, 1])
        self.assertEqual(out['hotspots'][0]['status'], 'error_prepare')

    def test_rank_uses_affected_share_not_a_sum_of_phases(self):
        mostly_ok = self.cue(1)
        repeat = self.cue(2)
        self.sample(100, None, mostly_ok)
        self.sample(10, None, mostly_ok)
        self.sample(25, None, repeat)
        out = review_rehearsal(self.saved())
        self.assertEqual([row['cue_number'] for row in out['hotspots']], [2, 1])
        self.assertIsNone(out['playback']['timeline_drops'])

    def test_encoder_and_timeline_counters_remain_separate(self):
        cue = self.cue(1)
        self.sample(20, 2, cue)
        self.history.recording('recA', 'wall', 60, 120, 6, preexisting=True)
        self.history.recording('recA', 'wall', 60, 150, 10, outcome='complete')
        self.history.recording('recB', 'review', 30, 25, 1, outcome='cancelled')
        out = review_rehearsal(self.saved())
        self.assertEqual(out['playback']['timeline_drops'], 2)
        self.assertEqual(out['observed_encoder_drops'], 5)
        self.assertEqual(out['recordings'][0]['written'], 30)
        self.assertTrue(out['recordings'][0]['preexisting'])

    def test_unavailable_measurements_and_normal_stops_do_not_become_faults(self):
        cue = self.cue(5, kind='audio')
        self.sample(None, None, cue)
        self.history.event('stopped', cue, 4)
        out = review_rehearsal(self.saved())
        self.assertIsNone(out['playback']['timeline_drops'])
        self.assertIsNone(out['playback']['over_budget_frames'])
        self.assertEqual(out['playback']['sampled_frames'], 1)
        self.assertEqual(out['hotspots'], [])
        self.assertIsNone(out['launch_timing'][0]['request_to_first_render_ms'])
        self.assertIn('Missing measurements are not zero.', out['caveats'][0])

    def test_incomplete_empty_logs_are_not_a_pass(self):
        self.history.attempt_limit_reached = True
        self.history.freeze('sampling_error')
        out = review_rehearsal(self.history.report())
        self.assertEqual(len(out['caveats']), 3)
        self.assertIsNone(out['observed_encoder_drops'])

    def test_shortlists_are_bounded_but_keep_total_counts(self):
        for number in range(1, 5):
            cue = self.cue(number)
            self.sample(30, number, cue)
        out = review_rehearsal(self.saved(), limit=2)
        self.assertEqual(out['hotspot_count'], 4)
        self.assertEqual(out['launch_count'], 4)
        self.assertEqual([row['cue_number'] for row in out['hotspots']], [4, 3])
        with self.assertRaisesRegex(ValidationError, 'shortlist limit'):
            review_rehearsal(self.history.report(), limit=0)

    def test_schema_wrong_budget_and_bad_numbers_are_rejected(self):
        base = self.saved()
        for changes in ({'kind': 'tdimagefx.show'}, {'schema_version': True}, {'target_fps': 0},
                        {'frame_budget_ms': 33.333}, {'duration_s': float('nan')}, {'recordings': None}):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                review_rehearsal(dict(base, **changes))

    def test_inconsistent_or_negative_measurements_are_rejected(self):
        cue = self.cue(1)
        self.sample(23, 0, cue)
        base = self.saved()
        for changes in ({'timing_samples': 31}, {'over_budget_frames': 7}, {'timeline_drops': -1},
                        {'worst_ms': None}, {'timeline_drops': True}):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                review_rehearsal(dict(base, playback=dict(base['playback'], **changes)))

    def test_load_is_read_only_and_rejects_nonlocal_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.write(Path(temp).resolve() / 'log.json', self.saved())
            before = (path.read_bytes(), path.stat().st_mtime_ns)
            self.assertEqual(load_rehearsal_review(path)['cue_attempts'], 0)
            self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before)
        with patch('tdimagefx.rehearsal_review._probe') as probe:
            with self.assertRaises(ValidationError):
                load_rehearsal_review(Path('//network-machine/logs/log.json'))
        probe.assert_not_called()

    def test_cli_latest_uses_saved_rehearsal_logs_and_json_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            a = self.write(root / '.imagefx/rehearsals/rehearsal-first.json', self.saved())
            os.utime(a, (10, 10))
            newer = RehearsalLog(30, clock=lambda: 0)
            self.write(a.with_name('rehearsal-newest.json'), newer.report())
            self.write(a.with_name('ignored.json'), base := self.saved())
            stdout = StringIO()
            with patch.object(cli, 'ROOT', root), redirect_stdout(stdout):
                self.assertEqual(cli.main(['--latest', '--json']), 0)
            self.assertEqual(json.loads(stdout.getvalue())['target_fps'], 30)
            self.assertEqual(json.loads(a.read_bytes()), base)

    def test_cli_text_keeps_planned_wait_and_recording_context_separate(self):
        cue = self.cue(6, prewait=2, name='山水')
        self.sample(24, 1, cue, rendered=(cue,))
        self.history.recording('r', 'review', 60, 25, 3, outcome='complete')
        with tempfile.TemporaryDirectory() as temp:
            path = self.write(Path(temp).resolve() / 'report.json', self.saved())
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(cli.main([str(path)]), 0)
        text = stdout.getvalue()
        self.assertIn('Cue 006 "山水"', text)
        self.assertIn('configured wait 2 s', text)
        self.assertIn('1 timeline drops', text)
        self.assertIn('mean 24 ms, worst 24 ms; peak GPU memory 567 MB.', text)
        self.assertIn('3 encoder drops', text)

    def test_cli_reports_missing_private_log_without_creating_a_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            stderr = StringIO()
            with patch.object(cli, 'ROOT', root), redirect_stderr(stderr):
                self.assertEqual(cli.main(['--latest']), 1)
            self.assertIn('Stop & Save Rehearsal Log', stderr.getvalue())
            self.assertEqual(list(root.iterdir()), [])

    def test_cli_shows_starting_setup_and_discloses_shortened_sections(self):
        self.cue(1)
        self.cue(2)
        self.history.recording('a', 'wall', 60, 90, 3, outcome='complete')
        self.history.recording('b', 'review', 60, 80, 2, outcome='complete')
        log = dict(self.saved(), initial_context=dict(render_width=1920, render_height=1080,
                                                       output_mode='wall', routing='show', master_blackout=False))
        stdout = StringIO()
        with redirect_stdout(stdout):
            cli._text_report(review_rehearsal(log, limit=1))
        report = stdout.getvalue()
        self.assertIn('1920 x 1080 per panel; output mode "wall"; routing "show"; master blackout off', report)
        self.assertIn('Showing 1 of 2 attempts with GO timing.', report)
        self.assertIn('Showing 1 of 2 recording jobs.', report)
        self.assertIn('Observed encoder drops: 5 across 2 recorded jobs.', report)


if __name__ == '__main__':
    unittest.main()
