"""Show Transfer Check: cue-specific dependencies with no playback side effects."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tdimagefx.errors import ValidationError
from tdimagefx.show import SHOW_KIND, new_cue, validate_look_media
from tdimagefx.show_transfer import _probe, check_show_transfer


TOOL = Path(__file__).resolve().parents[1] / "tools/check_show_transfer.py"


class ShowTransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.show_dir = self.root / "Saved Show"
        self.show_dir.mkdir()
        self.library = self.root / "ImageFX"
        self.library.mkdir()
        self.show = self.show_dir / "Show.json"

    def save(self, *cues, mapping=None):
        data = {"kind": SHOW_KIND, "schema_version": 1, "cues": [dict(new_cue(), **cue) for cue in cues]}
        if mapping is not None:
            data["mapping"] = mapping
        return self.show.write_text(json.dumps(data), encoding="utf-8")

    def asset(self, relative, *, base=None):
        path = (base or self.show_dir) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"not a decoder test")
        return path

    def report(self):
        return check_show_transfer(self.show, self.library)

    def cli(self, *flags):
        return subprocess.run([sys.executable, "-B", str(TOOL), str(self.show), "--library-root", str(self.library), *flags],
                              cwd=self.root, capture_output=True, encoding="utf-8", check=False,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"))

    def test_only_show_json_is_read_and_nothing_is_written(self):
        self.asset("media/山水.png")
        self.save({"source": "media/山水.png"}, {"name": "Procedural", "kind": "visual"})
        read = Path.read_bytes
        before = {path: read(path) for path in self.root.rglob("*") if path.is_file()}

        def read_show_only(path):
            self.assertEqual(path, self.show)
            return read(path)

        with patch.object(Path, "read_bytes", autospec=True, side_effect=read_show_only):
            report = self.report()
        self.assertEqual(report["summary"], {"cues": 2, "file_references": 1, "playback_references": 1,
                                            "errors": 0, "warnings": 0})
        self.assertEqual(report["files"][0]["portability"], "relative")
        self.assertEqual(report["files"][0]["status"], "found")
        self.assertEqual(before, {path: read(path) for path in self.root.rglob("*") if path.is_file()})

    def test_absolute_and_outside_paths_warn_even_when_they_exist(self):
        outside = self.asset("Shared/cue.png", base=self.root)
        self.asset("reuse.png")
        self.save({"source": str(outside)}, {"source": "../Shared/cue.png"},
                  {"source": "../Saved Show/reuse.png"})
        report = self.report()
        self.assertEqual(report["summary"]["warnings"], 3)
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual([(row["cue"], row["portability"]) for row in report["files"]],
                         [(1, "absolute"), (2, "outside_base"), (3, "outside_base")])

    def test_missing_main_media_audio_and_directory_are_separate_blockers(self):
        (self.show_dir / "not-media.wav").mkdir()
        self.save({"source": "gone.mov"}, {"kind": "audio"}, {"kind": "audio", "source": "not-media.wav"},
                  {"enabled": False, "source": "disabled.mp4"}, {"kind": "blackout", "source": "stale.mp4"})
        report = self.report()
        self.assertEqual([(row["status"], row["level"]) for row in report["files"]],
                         [("missing", "error"), ("unset", "error"), ("invalid", "error"),
                          ("missing", "info"), ("missing", "info")])
        self.assertEqual(report["summary"]["errors"], 3)

    def test_urls_and_windows_network_paths_are_not_probed(self):
        self.save({"source": "https://example.invalid/video?private=do-not-print"},
                  {"source": r"\\network-machine\share\media.png"}, {"source": "//network-machine/share/alt.png"},
                  {"source": "Q:cue.png"})
        with patch("tdimagefx.show_transfer._probe", wraps=_probe) as calls:
            report = self.report()
        calls.assert_called_once_with(self.show)
        self.assertNotIn("do-not-print", json.dumps(report))
        self.assertEqual([row["portability"] for row in report["files"]],
                         [None, "network_or_device", "network_or_device", "platform_specific"])
        self.assertEqual(report["summary"]["errors"], 4)
        with patch("tdimagefx.show_transfer._probe") as probe:
            with self.assertRaisesRegex(ValidationError, "not drive-relative"):
                check_show_transfer(Path("Q:show.json"), self.library)
        probe.assert_not_called()

    def test_probe_stops_at_a_link_or_remote_drive(self):
        link = self.show_dir / "media-alias"
        child = link / "movie.mov"
        original = Path.lstat

        def metadata(path):
            self.assertNotEqual(path, child)
            if path == link:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)

        with patch.object(Path, "lstat", autospec=True, side_effect=metadata):
            self.assertEqual(_probe(child)[0], "unchecked")
        with patch("tdimagefx.show_transfer._remote_drive", return_value=True), patch.object(Path, "lstat") as lstat:
            self.assertEqual(_probe(child)[0], "unchecked")
            lstat.assert_not_called()

    def test_layer_file_selection_uses_native_auto_and_transparent_behavior(self):
        look = {"toggles": {"Layercompositeenabled": True},
                "modules": {"layer_composite": {"Backdropsource": "auto", "Topsource": "file"}},
                "layer_files": {"Backdropfile": "back.png", "Topfile": ""}}
        second = dict(look, modules={"layer_composite": {"Backdropsource": "effects", "Topsource": "auto"}})
        self.asset("back.png")
        self.save({"look": look}, {"look": second})
        validate_look_media(look, self.show_dir)
        report = self.report()
        self.assertEqual([(row["cue"], row["usage"], row["status"], row["level"]) for row in report["files"]],
                         [(1, "playback", "found", "ok"), (1, "inactive", "unset", "warning"),
                          (2, "inactive", "found", "info")])

    def test_layer_selection_activates_only_the_visible_independent_branch(self):
        self.asset("layer-A.mov")
        branch = {"toggles": {"Inkdreamenabled": True}, "modules": {"ink_dream_flow": {"Danceenabled": True}},
                  "force_files": {"ink_dream_flow": {"Dancecache": "missing-flow.json"}}}
        look = {"toggles": {"Layercompositeenabled": True, "Imagecompositionenabled": False},
                "modules": {"layer_composite": {"Backdropsource": "effects_a", "Topsource": "effects_b"},
                            "image_composition": {"Avisible": True, "Bvisible": False}},
                "composition_files": {"Afile": "layer-A.mov", "Bfile": "hidden-B.mov"},
                "branches": {"a_effects": branch, "b_effects": branch}}
        self.save({"look": look})
        with self.assertRaisesRegex(ValueError, "Missing prepared Dance Forces cache"):
            validate_look_media(look, self.show_dir)
        report = self.report()
        self.assertEqual([(row["path"], row["area"], row["usage"]) for row in report["files"]],
                         [("layer-A.mov", "Main look", "playback"), ("hidden-B.mov", "Main look", "inactive"),
                          ("missing-flow.json", "Effects A", "playback"), ("missing-flow.json", "Effects B", "inactive")])
        self.assertEqual(report["summary"]["errors"], 1)

    def test_recorded_motion_needs_caches_and_selected_puppet_not_original_videos(self):
        self.asset("recorded-force.json")
        self.asset("fan-rgba.mov")
        look = {"toggles": {"Inkbrushenabled": True, "Inkradialenabled": True, "Dancepuppetenabled": True},
                "modules": {"ink_brush_flow": {"Danceenabled": True}, "ink_radial_flow": {"Danceenabled": True},
                            "dance_puppet": {"Characters": "fan"}},
                "force_files": {"ink_brush_flow": {"Dancecache": "recorded-force.json", "Dancevideo": "raw-dancers.mp4"}},
                "puppet_files": {"Fanrenderfile": "fan-rgba.mov", "Renderfile": "unselected-both.mov",
                                 "Dancevideo": "raw-dancers.mp4"}}
        self.save({"look": look})
        report = self.report()
        self.assertEqual([(row["path"], row["status"]) for row in report["files"] if row["usage"] == "playback"],
                         [("recorded-force.json", "found"), (None, "unset"), ("fan-rgba.mov", "found")])
        self.assertEqual([row["status"] for row in report["files"] if row["usage"] == "authoring"], ["missing", "missing"])
        self.assertEqual(report["summary"]["errors"], 1)
        self.assertEqual(report["target_checks"]["live_motion"], [])

    def test_live_motion_stereo_and_explicit_routing_are_target_checks(self):
        self.asset("score.wav")
        self.asset("audio-video.mov")
        look = {"toggles": {"Inkdreamenabled": True, "Imagecompositionenabled": True},
                "modules": {"ink_dream_flow": {"Danceenabled": True, "Dancesource": "live"}},
                "branches": {"a_effects": {"toggles": {"Dancepuppetenabled": True},
                                          "modules": {"dance_puppet": {"Sourcemode": "live"}}}}}
        self.save({"look": look, "channels": "1_3", "projection": "p2"},
                  {"kind": "audio", "source": "score.wav", "look": look},
                  {"source": "audio-video.mov", "movie_audio": True},
                  {"enabled": False, "look": look, "projection": "p2"})
        report = self.report()
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["target_checks"]["projection"], {"cues": [1, 3], "explicit_outputs": [1, 3], "inherits_routing": True})
        self.assertEqual(report["target_checks"]["stereo_audio_cues"], [2, 3])
        self.assertEqual([(row["cue"], row["area"], row["worker"]) for row in report["target_checks"]["live_motion"]],
                         [(1, "Main look", "Dance Force"), (1, "Effects A", "Dance Puppet")])

    def test_image_masks_use_library_root_and_ignore_inactive_polygon_mask_files(self):
        self.asset("masks/left.png", base=self.library)
        self.asset("masks/wrong.mov", base=self.library)
        self.save(mapping={"Output1maskenabled": True, "Output1maskshape": "image", "Output1maskfile": "masks/left.png",
                           "Output2maskenabled": True, "Output2maskshape": "polygon", "Output2maskfile": "unused.png",
                           "Output3maskenabled": True, "Output3maskshape": "image", "Output3maskfile": "masks/wrong.mov"})
        report = self.report()
        self.assertEqual([(row["cue"], row["relative_to"], row["status"], row["level"]) for row in report["files"]],
                         [(None, "library", "found", "ok"), (None, "library", "missing", "info"),
                          (None, "library", "invalid", "error")])
        self.save(mapping={"Output3maskenabled": True, "Output3maskshape": "image"})
        self.assertEqual(self.report()["files"][0]["status"], "unset")

    def test_bad_media_groups_are_attributed_to_the_cue_without_hiding_later_cues(self):
        self.save({"look": {"toggles": {"Layercompositeenabled": True}, "layer_files": ["invalid"]}},
                  {"source": "later-missing.png"})
        report = self.report()
        self.assertEqual(report["summary"]["errors"], 2)
        self.assertEqual(report["issues"][0]["cue"], 1)
        self.assertEqual(report["files"][0]["cue"], 2)

    def test_respects_the_show_size_budget_not_the_generic_json_budget(self):
        self.save()
        with self.show.open("ab") as stream:
            stream.write(b" " * (8 * 1024 * 1024))
        self.assertEqual(self.report()["summary"]["cues"], 0)
        with patch("tdimagefx.show_transfer.MAX_SHOW_BYTES", 1024):
            with self.assertRaisesRegex(ValidationError, "1024-byte limit"):
                self.report()

    def test_cli_reports_errors_warnings_and_invalid_documents_with_distinct_codes(self):
        absolute = self.asset("portable after relink.png")
        self.save({"source": str(absolute)})
        warning = self.cli("--json")
        self.assertEqual(warning.returncode, 0, warning.stderr)
        self.assertEqual(json.loads(warning.stdout)["summary"]["warnings"], 1)
        self.save({"name": "Opening", "source": "no-file.mov"})
        failure = self.cli()
        self.assertEqual(failure.returncode, 1, failure.stderr)
        self.assertIn('Cue 001 "Opening"', failure.stdout)
        self.assertIn("[ERROR]", failure.stdout)
        self.show.write_text('{"kind":"unknown"}', encoding="utf-8")
        invalid = self.cli()
        self.assertEqual(invalid.returncode, 2)
        self.assertNotIn("Traceback", invalid.stderr)

    def test_cli_full_text_includes_inactive_references(self):
        self.asset("masks/left.png", base=self.library)
        self.save({"enabled": False, "source": "unused-video.mp4"},
                  mapping={"Output1maskenabled": True, "Output1maskshape": "image", "Output1maskfile": "masks/left.png"})
        short, full = self.cli(), self.cli("--all")
        self.assertEqual((short.returncode, full.returncode), (0, 0))
        self.assertIn(f"Relative cue media base: {json.dumps(str(self.show_dir), ensure_ascii=False)}", short.stdout)
        self.assertIn(f"Relative projector mask base: {json.dumps(str(self.library), ensure_ascii=False)}", short.stdout)
        self.assertNotIn("unused-video.mp4", short.stdout)
        self.assertIn("unused-video.mp4", full.stdout)


if __name__ == "__main__":
    unittest.main()
