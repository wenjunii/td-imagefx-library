"""Private, relocatable show packs and separately applied projection calibration."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tdimagefx.errors import SecurityError
from tdimagefx.show import SHOW_KIND, new_cue
from tdimagefx.show_pack import (
    MANIFEST, PREVIEW, TARGET, PackError, _CALIBRATION, plan_pack, prepare_target_show, verify_pack, write_pack,
)
from tdimagefx.show_transfer import check_show_transfer
from tools import pack_show


class ShowPackTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.library = self.root / "ImageFX"
        self.library.mkdir()
        self.shows = self.root / "Saved Shows"
        self.shows.mkdir()
        self.original = self.shows / "Source.show.json"

    @staticmethod
    def read(path):
        return json.loads(path.read_bytes())

    def save(self, *cues, mapping=None, path=None):
        path = path or self.original
        document = {"kind": SHOW_KIND, "schema_version": 1, "cues": [dict(new_cue(), **cue) for cue in cues], "mapping": mapping or {}}
        path.write_text(json.dumps(document), encoding="utf-8")
        return document

    def asset(self, name, payload=b"fixture playback bytes", *, base=None):
        path = (base or self.shows) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        return path

    def plan(self, name="fixture"):
        return plan_pack(self.original, self.library, name)

    @staticmethod
    def calibration(**changes):
        result = {key: 0 for key in _CALIBRATION}
        for i in (1, 2, 3):
            prefix = f"Output{i}"
            for field, val in dict(bry=0, brx=1, trx=1, try_=1, tly=1, width=1920, height=1080,
                                   maskenabled=False, maskshape="rectangle", maskfile="", maskpolygon="[]",
                                   gamma=1, brightness=1, cropright=1, croptop=1, blackout=False).items():
                result[prefix + field.rstrip("_")] = val
        return dict(result, **changes)

    def test_dry_run_deduplicates_and_never_writes(self):
        image = self.asset("original/山水.png")
        self.save({"source": str(image)}, {"source": "original/../original/山水.png"})
        before = self.original.read_bytes()
        plan = self.plan()
        self.assertEqual(plan.errors, [])
        self.assertEqual(plan.summary()["playback_references"], 2)
        self.assertEqual(plan.summary()["media_files"], 1)
        self.assertEqual(plan.summary()["media_bytes"], image.stat().st_size)
        self.assertEqual(self.original.read_bytes(), before)
        self.assertFalse((self.library / ".imagefx").exists())

    def test_written_pack_relocates_and_preserves_cue_intent(self):
        image = self.asset("source.jpg")
        audio = self.asset("music.wav")
        original = self.save({"source": str(image), "name": "Opening", "notes": "Stand by", "projection": "p2", "fade": 2.5},
                             {"source": str(audio), "kind": "audio", "loop": True}, {"kind": "blackout"},
                             mapping={"Routingmode": "independent", "Cuemediafit": "cover", "Sharedtrack": 2, "Output2track": 3})
        before = self.original.read_bytes()
        folder = write_pack(self.plan())
        moved = self.root / "Moved Copy"
        self.assertTrue(folder.resolve().is_relative_to(self.root))
        self.assertEqual(moved.parent.resolve(), self.root)
        folder.rename(moved)
        manifest = verify_pack(moved, self.library)
        preview = self.read(moved / PREVIEW)
        self.assertEqual(preview["mapping"], original["mapping"])
        self.assertEqual(len(manifest["assets"]), 2)
        for original_cue, packed_cue in zip(original["cues"], preview["cues"]):
            self.assertEqual(dict(packed_cue, source=original_cue["source"]), original_cue)
        self.assertEqual(check_show_transfer(moved / PREVIEW, self.library)["summary"]["errors"], 0)
        self.assertEqual(self.original.read_bytes(), before)

    def test_pack_relinks_active_layer_composite_branch_and_motion_fields(self):
        a = self.asset("a.png")
        top = self.asset("top.png")
        puppet = self.asset("fan.mov")
        cache = self.asset("motion.json", b'{"kind":"tdimagefx.dance-forces.motion","schema_version":1}')
        look = {"toggles": {"Layercompositeenabled": True},
                "modules": {"layer_composite": {"Backdropsource": "effects_a", "Topsource": "file"},
                            "image_composition": {"Bvisible": False}},
                "layer_files": {"Topfile": str(top)}, "composition_files": {"Afile": str(a), "Bfile": "old-hidden.png"},
                "branches": {"a_effects": {"toggles": {"Inkdreamenabled": True, "Dancepuppetenabled": True},
                                          "modules": {"ink_dream_flow": {"Danceenabled": True}, "dance_puppet": {"Characters": "fan"}},
                                          "force_files": {"ink_dream_flow": {"Dancecache": str(cache), "Dancevideo": "source-footage.mp4"}},
                                          "puppet_files": {"Fanrenderfile": str(puppet), "Renderfile": "unused.mov"}},
                             "b_effects": {}}}
        self.save({"source": str(a), "look": look}, {"enabled": False, "source": "disabled.png"})
        folder = write_pack(self.plan())
        doc = self.read(folder / PREVIEW)
        out = doc["cues"][0]["look"]
        branch = out["branches"]["a_effects"]
        self.assertEqual(out["composition_files"]["Afile"], doc["cues"][0]["source"])
        self.assertEqual(out["composition_files"]["Bfile"], "")
        self.assertEqual(doc["cues"][1]["source"], "")
        self.assertEqual(branch["force_files"]["ink_dream_flow"]["Dancevideo"], "")
        self.assertEqual(branch["puppet_files"]["Renderfile"], "")
        paths = [(branch["puppet_files"]["Fanrenderfile"], puppet),
                 (branch["force_files"]["ink_dream_flow"]["Dancecache"], cache), (out["layer_files"]["Topfile"], top)]
        for relative, source in paths:
            self.assertEqual((folder / relative).read_bytes(), source.read_bytes())
        self.assertEqual(len(verify_pack(folder, self.library)["assets"]), 4)

    def test_source_projector_masks_and_geometry_stay_out_of_pack(self):
        self.save({"kind": "blackout"}, mapping={"Routingmode": "panoramic", "Panoramaoverlap": .08,
                  "Output1blx": .13, "Output1maskenabled": True, "Output1maskshape": "image",
                  "Output1maskfile": r"\\network-machine\masks\shape.png", "Windowx": -1920})
        folder = write_pack(self.plan())
        self.assertEqual(verify_pack(folder, self.library)["assets"], [])
        self.assertEqual(self.read(folder / PREVIEW)["mapping"], {"Routingmode": "panoramic", "Panoramaoverlap": .08})

    def test_missing_remote_unsupported_or_empty_playback_blocks_publication(self):
        self.asset("preferences.json", b'{"kind":"settings"}')
        self.asset("empty.png", b"")
        self.save({"kind": "audio"}, {"source": "not-found.png"}, {"source": r"\\network-machine\media\image.png"},
                  {"source": "preferences.json"}, {"source": "empty.png"})
        plan = self.plan()
        self.assertEqual(len(plan.errors), 5)
        for num in range(1, 6):
            self.assertIn(f"Cue {num:03d}", plan.errors[num - 1])
        with self.assertRaisesRegex(PackError, "blockers"):
            write_pack(plan)
        self.assertFalse((self.library / ".imagefx").exists())

    def test_a_cache_must_be_a_dance_force_document(self):
        self.asset("preferences.json", b'{"kind":"settings"}')
        self.save({"look": {"toggles": {"Inkbrushenabled": True}, "modules": {"ink_brush_flow": {"Danceenabled": True}},
                            "force_files": {"ink_brush_flow": {"Dancecache": "preferences.json"}}}})
        self.assertIn("prepared Dance Force v1", self.plan().errors[0])

    def test_deduplication_does_not_bypass_the_role_format_check(self):
        self.asset("image.png")
        self.save({"source": "image.png", "look": {"toggles": {"Inkbrushenabled": True},
                   "modules": {"ink_brush_flow": {"Danceenabled": True}},
                   "force_files": {"ink_brush_flow": {"Dancecache": "image.png"}}}})
        plan = self.plan()
        self.assertIn("prepared Dance Force JSON cache", plan.errors[0])
        self.assertEqual(len(plan.assets), 1)
        self.assertFalse(plan.output.exists())

    def test_dry_run_reports_insufficient_space_without_creating_files(self):
        self.asset("image.png")
        self.save({"source": "image.png"})
        with patch("tdimagefx.show_pack.shutil.disk_usage", return_value=SimpleNamespace(free=256)):
            plan = self.plan()
        result = plan.summary()
        self.assertEqual(result["available_bytes"], 256)
        self.assertGreater(result["required_bytes"], result["media_bytes"] + result["preview_bytes"])
        self.assertIn("Not enough free space", plan.errors[0])
        self.assertFalse(plan.output.parent.exists())

    def test_create_rechecks_space_after_a_passing_dry_run(self):
        self.save()
        plan = self.plan()
        self.assertEqual(plan.errors, [])
        with patch("tdimagefx.show_pack.shutil.disk_usage", return_value=SimpleNamespace(free=256)):
            with self.assertRaisesRegex(PackError, "Not enough free space"):
                write_pack(plan)
        self.assertFalse(plan.output.parent.exists())

    def test_pack_refuses_unsafe_names_and_a_linked_private_folder(self):
        self.save()
        with self.assertRaises(PackError):
            self.plan("../escape")
        with self.assertRaises(SecurityError):
            self.plan("con")
        real_lstat = Path.lstat

        def lstat(path):
            if path == self.library / ".imagefx":
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return real_lstat(path)

        with patch.object(Path, "lstat", autospec=True, side_effect=lstat):
            with self.assertRaisesRegex(PackError, "private show-packs folder"):
                self.plan()

    def test_existing_pack_and_original_are_not_overwritten(self):
        self.save()
        plan = self.plan()
        folder = write_pack(plan)
        before = (folder / PREVIEW).read_bytes()
        with self.assertRaisesRegex(PackError, "already exists"):
            self.plan()
        with self.assertRaises(PackError):
            write_pack(plan)
        self.assertEqual((folder / PREVIEW).read_bytes(), before)

    def test_changed_source_cleans_temporary_pack_before_publication(self):
        image = self.asset("a.png")
        self.save({"source": str(image)})
        plan = self.plan()
        image.write_bytes(b"a replacement of different size")
        with self.assertRaisesRegex(PackError, "changed before packing"):
            write_pack(plan)
        self.assertFalse(plan.output.exists())
        self.assertEqual(list(plan.output.parent.iterdir()), [])

    def test_verify_detects_tampered_bytes_and_extra_media(self):
        self.asset("source.jpg", b"original")
        self.save({"source": "source.jpg"})
        folder = write_pack(self.plan())
        media = folder / "media/0001.jpg"
        media.write_bytes(b"changed!")
        with self.assertRaisesRegex(PackError, "SHA-256 mismatch"):
            verify_pack(folder, self.library)
        media.write_bytes(b"original")
        (folder / "media/other.jpg").write_bytes(b"extras")
        with self.assertRaisesRegex(PackError, "does not match the manifest"):
            verify_pack(folder, self.library)

    def test_verify_will_not_follow_traversal_from_a_manifest(self):
        self.asset("source.jpg")
        self.save({"source": "source.jpg"})
        folder = write_pack(self.plan())
        manifest_file = folder / MANIFEST
        manifest = self.read(manifest_file)
        manifest["assets"][0]["path"] = "media/../outside.jpg"
        manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(PackError, "Unexpected or duplicate media path"):
            verify_pack(folder, self.library)

    def test_target_copy_uses_target_geometry_without_changing_either_input(self):
        self.asset("a.png")
        self.asset("masks/local.png", base=self.library)
        self.save({"source": "a.png", "track": 3}, mapping={"Routingmode": "independent", "Output1track": 3, "Output1blx": .13})
        folder = write_pack(self.plan())
        destination = self.shows / "Destination.show.json"
        self.save({"source": "offline-original-cue.png"}, path=destination,
                  mapping=self.calibration(Output1blx=.2, Output1maskenabled=True, Output1maskshape="image", Output1maskfile="masks/local.png",
                                           Output1track=1, Panoramaoverlap=.07, Testpattern=True))
        before = (destination.read_bytes(), (folder / PREVIEW).read_bytes())
        target = prepare_target_show(folder, destination, self.library)
        self.assertFalse(target.exists())
        self.assertEqual(prepare_target_show(folder, destination, self.library, write=True), target)
        self.assertEqual(target.name, TARGET)
        doc = self.read(target)
        self.assertEqual(doc["cues"], self.read(folder / PREVIEW)["cues"])
        self.assertEqual(doc["mapping"]["Output1blx"], .2)
        self.assertEqual(doc["mapping"]["Output1track"], 3)
        self.assertEqual(doc["mapping"]["Panoramaoverlap"], .07)
        self.assertFalse(doc["mapping"]["Testpattern"])
        self.assertEqual(check_show_transfer(target, self.library)["summary"]["errors"], 0)
        self.assertEqual(before, (destination.read_bytes(), (folder / PREVIEW).read_bytes()))
        with self.assertRaisesRegex(PackError, "already exists"):
            prepare_target_show(folder, destination, self.library, write=True)

    def test_invalid_target_mapping_or_missing_target_mask_cannot_create_a_show(self):
        self.save()
        folder = write_pack(self.plan())
        destination = self.shows / "Destination.show.json"
        for mapping, message in (({"Windowx": 0}, "Save a fresh"),
                                 (self.calibration(Output2cropleft=.95, Output2cropright=.9), "empty crop"),
                                 (self.calibration(Output3maskenabled=True, Output3maskshape="image", Output3maskfile="mask.png"), "Destination mask")):
            self.save(path=destination, mapping=mapping)
            with self.assertRaisesRegex(PackError, message):
                prepare_target_show(folder, destination, self.library, write=True)
        self.assertFalse((folder / TARGET).exists())

    def test_cli_defaults_to_dry_run_and_verifies_an_explicit_write(self):
        self.save()
        stdout = StringIO()
        args = ["pack", str(self.original), "--name", "fixture", "--json"]
        with patch.object(pack_show, "ROOT", self.library), redirect_stdout(stdout):
            self.assertEqual(pack_show.main(args), 0)
            self.assertEqual(json.loads(stdout.getvalue())["status"], "dry-run")
            self.assertFalse((self.library / ".imagefx").exists())
            self.assertEqual(pack_show.main(args + ["--write"]), 0)
            self.assertEqual(pack_show.main(["verify", str(self.library / ".imagefx/show-packs/fixture")]), 0)


if __name__ == "__main__":
    unittest.main()
