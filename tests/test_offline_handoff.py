from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tdimagefx.errors import SecurityError
from tools import prepare_offline_handoff as handoff


class OfflineHandoffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Handoff Test")
        self.git("config", "user.email", "handoff-test@example.invalid")
        self.git("config", "core.autocrlf", "true")
        self.git("config", "core.excludesFile", str(self.root/"nonexistent-global-ignore"))
        self.write(".gitignore", "build/\n.imagefx/\n")
        self.write("README.md", "Committed guide\n")
        self.native_files = (handoff.MAIN_TOE, "touchdesigner/core/Library.tox", "packages/tdimagefx.test/1.0.0/tox/Effect.tox")
        self.show_source = "src/tdimagefx/show.py"
        self.module_source = "touchdesigner/scripts/show_rehearsal.py"
        for path in (*self.native_files, handoff.BUILDER, self.show_source, self.module_source):
            self.write(path, f"Fixture for {path}\n")
        self.record = dict(schema_version=1,
            results=dict(builder_errors=0, shader_errors=0, preview_errors=0),
            builder=dict(path=handoff.BUILDER, sha256=self.digest(handoff.BUILDER)),
            show_sources={self.show_source: self.digest(self.show_source)},
            module_sources={self.module_source: self.digest(self.module_source)},
            artifacts=[dict(path=p, bytes=(self.root/p).stat().st_size, sha256=self.digest(p))
                       for p in self.native_files])
        self.write_record()
        self.commit()
        self.pinned = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, stderr=subprocess.PIPE).decode().strip()

    def write(self, path, data):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data.encode("utf-8"))

    def digest(self, path):
        return hashlib.sha256((self.root/path).read_bytes()).hexdigest()

    def write_record(self):
        self.write(handoff.NATIVE_RECORD, json.dumps(self.record))

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--no-gpg-sign", "-m", "Snapshot")

    def prepare(self, revision="HEAD", target="5090"):
        return handoff.prepare_handoff(self.root, revision, target)

    def assert_no_handoff(self):
        parent = self.root/"build/handoffs/5090"
        self.assertFalse(list(parent.iterdir()) if parent.exists() else [])

    def test_export_pins_old_commit_and_ignores_worktree_and_local_show(self):
        self.write("README.md", "Newer committed guide\n")
        self.commit()
        self.write("README.md", "Dirty uncommitted guide\n")
        self.write(".imagefx/shows/current.json", "Local fixture only")
        self.write("private.mov", "Untracked fixture")
        folder = self.prepare(self.pinned[:12])
        result = json.loads((folder/"handoff.json").read_bytes())
        self.assertEqual(result["source_commit"], self.pinned)
        self.assertEqual(result["status"], "prepared_local_only")
        self.assertFalse(result["target_runtime_validated"])
        self.assertEqual(result["native_artifacts_verified"], 3)
        archive = folder/result["archive"]
        self.assertEqual(result["archive_sha256"], self.digest(archive))
        self.assertEqual((folder/"SHA256.txt").read_text(encoding="utf-8").split()[0], result["archive_sha256"])
        self.assertTrue((folder/"INSTALL.txt").is_file())
        with zipfile.ZipFile(archive) as contents:
            prefix = f"td-imagefx-library-{self.pinned[:12]}/"
            self.assertEqual(contents.read(prefix + "README.md"), b"Committed guide\n")
            self.assertFalse(any(".imagefx" in name or name.endswith("private.mov") for name in contents.namelist()))
        self.assertEqual((self.root/"README.md").read_bytes(), b"Dirty uncommitted guide\n")

    def test_does_not_replace_prepared_handoff(self):
        first = self.prepare()
        old = (first/"handoff.json").read_bytes()
        with self.assertRaisesRegex(handoff.HandoffError, "already exists"):
            self.prepare()
        self.assertEqual((first/"handoff.json").read_bytes(), old)

    def test_rejects_bad_target_and_missing_revision_before_writing(self):
        for target in ("../another", "user@machine", "con"):
            with self.subTest(target=target), self.assertRaises((handoff.HandoffError, SecurityError)):
                self.prepare(target=target)
        with self.assertRaisesRegex(handoff.HandoffError, "rev-parse"):
            self.prepare(revision="--other-option")
        self.assertFalse((self.root/"build").exists())

    def test_archive_attributes_cannot_substitute_or_omit_committed_data(self):
        self.write("README.md", "Git format: $Format:%H$\n")
        for rule, error in (("export-subst", "committed blob"), ("export-ignore", "inventory")):
            with self.subTest(rule=rule):
                self.write(".gitattributes", f"README.md {rule}\n")
                self.commit()
                with self.assertRaisesRegex(handoff.HandoffError, error):
                    self.prepare()
                self.assert_no_handoff()

    def test_refuses_committed_media_and_machine_local_path(self):
        self.write("media/private.mp4", "Synthetic fixture")
        self.commit()
        with self.assertRaisesRegex(handoff.HandoffError, "Machine-local file, media or model"):
            self.prepare()
        self.assert_no_handoff()
        self.git("rm", "-q", "media/private.mp4")
        self.write(".imagefx/shows/current.json", "Synthetic fixture")
        self.git("add", "-f", ".imagefx/shows/current.json")
        self.commit()
        with self.assertRaisesRegex(handoff.HandoffError, "Machine-local file, media or model"):
            self.prepare()
        self.assert_no_handoff()

    def test_only_public_codex_example_allowed(self):
        self.write(".codex/config.toml.example", "# Example settings only\n")
        self.commit()
        self.assertTrue((self.prepare()/"handoff.json").is_file())
        self.write(".codex/config.toml", "# Synthetic machine settings\n")
        self.commit()
        with self.assertRaisesRegex(handoff.HandoffError, "Machine-local file"):
            self.prepare()

    def test_redacts_credential_finding_and_leaves_no_ready_output(self):
        fixture = "ghp_" + ("w" * 40)
        self.write("config.txt", fixture)
        self.commit()
        with self.assertRaisesRegex(handoff.HandoffError, "Credential finding") as ctx:
            self.prepare()
        self.assertNotIn(fixture, str(ctx.exception))
        self.assert_no_handoff()

    def test_refuses_stale_toe_hash(self):
        self.write(handoff.MAIN_TOE, "Changed after native verification")
        self.commit()
        with self.assertRaisesRegex(handoff.HandoffError, "Recorded native hash mismatch"):
            self.prepare()
        self.assert_no_handoff()

    def test_refuses_incomplete_provenance(self):
        self.record["artifacts"].pop()
        self.write_record()
        self.commit()
        with self.assertRaisesRegex(handoff.HandoffError, "does not cover"):
            self.prepare()
        self.assert_no_handoff()

    def test_refuses_destination_not_git_ignored(self):
        self.write(".gitignore", ".imagefx/\n")
        self.commit()
        with self.assertRaisesRegex(handoff.HandoffError, "must be Git-ignored"):
            self.prepare()
        self.assertFalse((self.root/"build").exists())

    def test_verify_only_checks_the_pinned_bundle_without_rewriting_it(self):
        folder = self.prepare(self.pinned)
        before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()}
        self.write("README.md", "Uncommitted working copy")
        stdout = StringIO()
        with patch.object(handoff, "ROOT", self.root), redirect_stdout(stdout):
            self.assertEqual(handoff.main(["--revision", self.pinned, "--target", "5090", "--verify-only"]), 0)
        self.assertIn("Verified locally", stdout.getvalue())
        self.assertEqual(before, {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()})

    def test_verify_missing_handoff_never_creates_one(self):
        with self.assertRaisesRegex(handoff.HandoffError, "No prepared handoff"):
            handoff.verify_handoff(self.root, self.pinned, "5090")
        self.assertFalse((self.root/"build").exists())

    def test_verify_refuses_damaged_zip_and_missing_companion(self):
        folder = self.prepare()
        archive = next(folder.glob("*.zip"))
        original = archive.read_bytes()
        archive.write_bytes(bytes([original[0] ^ 1]) + original[1:])
        with self.assertRaisesRegex(handoff.HandoffError, "ZIP SHA-256"):
            handoff.verify_handoff(self.root, "HEAD", "5090")
        archive.write_bytes(original)
        (folder/"INSTALL.txt").unlink()
        with self.assertRaisesRegex(handoff.HandoffError, "Expected exactly"):
            handoff.verify_handoff(self.root, "HEAD", "5090")

    def test_verify_rechecks_git_blobs_even_when_sidecars_match_the_zip(self):
        folder = self.prepare()
        receipt_file = folder/"handoff.json"
        receipt = json.loads(receipt_file.read_bytes())
        archive = folder/receipt["archive"]
        with zipfile.ZipFile(archive) as source:
            entries = [(entry, source.read(entry)) for entry in source.infolist()]
        with zipfile.ZipFile(archive, "w") as changed:
            for entry, data in entries:
                changed.writestr(entry, b"Changed guide\n" if entry.filename.endswith("/README.md") else data)
        checksum = self.digest(archive)
        receipt.update(archive_sha256=checksum, archive_bytes=archive.stat().st_size)
        receipt_file.write_text(json.dumps(receipt), encoding="utf-8")
        (folder/"SHA256.txt").write_text(f"{checksum} *{archive.name}\n", encoding="utf-8")
        with self.assertRaisesRegex(handoff.HandoffError, "not the committed blob"):
            handoff.verify_handoff(self.root, "HEAD", "5090")

    def test_verify_refuses_a_changed_or_invalid_receipt(self):
        folder = self.prepare()
        path = folder/"handoff.json"
        receipt = json.loads(path.read_bytes())
        receipt["native_artifacts_verified"] = 0
        path.write_text(json.dumps(receipt), encoding="utf-8")
        with self.assertRaisesRegex(handoff.HandoffError, "verified archive metadata"):
            handoff.verify_handoff(self.root, "HEAD", "5090")
        path.write_text('{"target":"5090","target":"duplicated"}', encoding="utf-8")
        with self.assertRaisesRegex(handoff.HandoffError, "unique keys"):
            handoff.verify_handoff(self.root, "HEAD", "5090")

    def test_install_notes_run_the_check_before_touchdesigner_when_packaged(self):
        older = self.prepare()
        self.assertNotIn("Show Transfer Check", (older/"INSTALL.txt").read_text(encoding="utf-8"))
        for name in (handoff.SHOW_TRANSFER_TOOL, handoff.SHOW_TRANSFER_SOURCE):
            self.write(name, "# Show Transfer Check fixture\n")
        self.commit()
        newer = self.prepare()
        notes = (newer/"INSTALL.txt").read_text(encoding="utf-8")
        self.assertIn('".imagefx/shows/YourShow.json"', notes)
        self.assertLess(notes.index(handoff.SHOW_TRANSFER_TOOL), notes.index("Open TD_ImageFX_Library.toe"))

    def test_recheck_command_pins_the_resolved_commit_and_target(self):
        folder = self.prepare("HEAD", "test-rig")
        notes = (folder/"INSTALL.txt").read_text(encoding="utf-8")
        command = f"py -3.11 tools/prepare_offline_handoff.py --revision {self.pinned} --target test-rig --verify-only"
        self.assertIn(command, notes)
        self.assertLess(notes.index(command), notes.index(f"Transfer ImageFX-test-rig-{self.pinned[:12]}.zip"))
        self.assertIn(f"Get-FileHash -LiteralPath '.\\ImageFX-test-rig-{self.pinned[:12]}.zip' -Algorithm SHA256", notes)

    def add_codex_sources(self):
        self.write(".codex/config.toml.example",
                   'model = "public-fixture"\nmodel_reasoning_effort = "xhigh"\n[mcp_servers.test]\ncwd = "placeholder-dir"\n')
        self.write("tools/verify_local.py",
                   'raise RuntimeError("must never execute bundled code")\n'
                   'def _check_codex_model(): pass\n'
                   'def main():\n    parser.add_argument("--check-codex-model")\n    return _check_codex_model()\n')

    def test_codex_notes_require_top_level_public_defaults(self):
        for example in (b"invalid =", b"\xff", b'model = "test"', b'model_reasoning_effort = "xhigh"',
                        b'[mcp_servers.test]\nmodel = "nested"\nmodel_reasoning_effort = "xhigh"',
                        b'model = " "\nmodel_reasoning_effort = "xhigh"', b'model = 1\nmodel_reasoning_effort = "xhigh"'):
            with self.subTest(example=example):
                self.assertFalse(handoff._has_model_defaults(example))

    def test_codex_notes_depend_on_the_archived_example_and_checker_not_local_files(self):
        self.add_codex_sources()
        self.write("tools/verify_local.py", "# Earlier checker without model support\n")
        self.commit()
        older = self.git("rev-parse", "HEAD")
        self.add_codex_sources()
        self.commit()
        command = "py -3.11 tools/verify_local.py --check-codex-model"
        self.assertNotIn(command, (self.prepare(older)/"INSTALL.txt").read_text(encoding="utf-8"))
        self.write(".codex/config.toml", 'model = "private-fixture"\n')
        self.write(".codex/config.toml.example", "# No defaults in the working tree\n")
        self.write("tools/verify_local.py", "# No checker in the working tree\n")
        notes = (self.prepare()/"INSTALL.txt").read_text(encoding="utf-8")
        self.assertIn(command, notes)
        self.assertIn("skip for TouchDesigner playback", notes)
        self.assertIn("Preserve its MCP settings", notes)
        self.assertIn("model and model_reasoning_effort", notes)
        for value in ("private-fixture", "public-fixture", "placeholder-dir"):
            self.assertNotIn(value, notes)

    def test_pack_show_notes_require_all_runtime_files_and_use_target_copy(self):
        files = {handoff.PACK_SHOW_TOOL, handoff.PACK_SHOW_SOURCE, handoff.SHOW_TRANSFER_SOURCE}
        for name in files:
            with self.subTest(missing=name):
                self.assertNotIn("private Pack Show folder", handoff._instructions("test-rig", self.pinned, files - {name}))
        files.add(handoff.SHOW_TRANSFER_TOOL)
        notes = handoff._instructions("test-rig", self.pinned, files)
        self.assertIn("Copy the complete show pack separately", notes)
        self.assertIn("Load target.show.json, not preview.show.json.", notes)
        self.assertLess(notes.index("pack_show.py verify"), notes.index("pack_show.py prepare-target"))
        self.assertLess(notes.index("pack_show.py prepare-target"), notes.index("Open TD_ImageFX_Library.toe"))
        self.assertIn("If using an ordinary saved show JSON:", notes)

    def test_rehearsal_review_notes_require_the_bundled_reader_and_follow_capture(self):
        files = {"tools/review_rehearsal.py", "src/tdimagefx/rehearsal_review.py",
                 "src/tdimagefx/rehearsal.py", "src/tdimagefx/show_transfer.py"}
        command = "py -3.11 tools/review_rehearsal.py --latest"
        for name in files:
            with self.subTest(missing=name):
                self.assertNotIn(command, handoff._instructions("test-rig", self.pinned, files - {name}))
        notes = handoff._instructions("test-rig", self.pinned, files)
        self.assertLess(notes.index("Pre-Show Check and Rehearsal Log off-air"),
                        notes.index("Stop & Save Rehearsal Log"))
        self.assertLess(notes.index("Stop & Save Rehearsal Log"), notes.index(command))
        self.assertIn("A source-machine log is not evidence of target performance.", notes)
        self.assertIn("Keep logs private.", notes)

    def test_recorded_force_notes_require_the_bundled_renderer_and_rehearse_on_target(self):
        files = handoff.RECORDED_DANCE_FORCE_FILES | handoff.REHEARSAL_REVIEW_FILES
        heading = "For cues using recorded Dance Force:"
        for name in handoff.RECORDED_DANCE_FORCE_FILES:
            with self.subTest(missing=name):
                self.assertNotIn(heading, handoff._instructions("test-rig", self.pinned, files - {name}))
        notes = handoff._instructions("test-rig", self.pinned, files)
        self.assertIn("prepared motion JSON with the private show", notes)
        self.assertIn("Playback does not need the original dancer video or another analysis run.", notes)
        self.assertIn("destination's show canvas size and target FPS", notes)
        self.assertIn("separately from encoder drops", notes)
        self.assertLess(notes.index("Pre-Show Check and Rehearsal Log off-air"), notes.index(heading))
        self.assertLess(notes.index(heading), notes.index("Stop & Save Rehearsal Log"))

    def add_preload_sources(self):
        sources = {
            "touchdesigner/scripts/build_show_control.py":
                'labels = ("Smart Auto-Preload", "Adaptive Preload Budget", "Visual Standby")\n',
            "touchdesigner/extensions/ShowControlExt.py":
                "def _auto_preload(): pass\ndef _standby_status(): pass\n",
            "src/tdimagefx/show.py":
                "def automatic_visual(): pass\ndef preload_budget_ms(): pass\n",
        }
        for path, body in sources.items():
            self.write(path, body)
            self.record["show_sources"][path] = self.digest(path)
        self.write_record()

    def test_smart_preload_guide_uses_the_pinned_build_not_filenames_or_worktree(self):
        self.add_preload_sources()
        builder = "touchdesigner/scripts/build_show_control.py"
        self.write(builder, 'labels = ("Smart Auto-Preload", "Adaptive Preload Budget")\n')
        self.record["show_sources"][builder] = self.digest(builder)
        self.write_record()
        self.commit()
        older = self.git("rev-parse", "HEAD")
        self.add_preload_sources()
        self.commit()
        self.assertNotIn("Smart Auto-Preload", (self.prepare(older)/"INSTALL.txt").read_text(encoding="utf-8"))
        self.write(builder, "# Uncommitted transport change\n")
        notes = (self.prepare()/"INSTALL.txt").read_text(encoding="utf-8")
        self.assertIn("Smart Auto-Preload off (default)", notes)
        self.assertIn("Leave Adaptive Preload Budget on", notes)
        self.assertIn("Preload Selected, wait for READY", notes)
        self.assertIn("first-load and warmed runs", notes)
        self.assertIn("movies with audio enabled and live cameras", notes)
        self.assertLess(notes.index("Pre-Show Check"), notes.index("Visual Standby"))
        self.assertLess(notes.index("Visual Standby"), notes.index("Verify the actual projectors"))

    def test_smart_preload_guide_requires_native_bound_runtime(self):
        self.add_preload_sources()
        del self.record["show_sources"]["touchdesigner/extensions/ShowControlExt.py"]
        self.write_record()
        self.commit()
        self.assertNotIn("Smart Auto-Preload", (self.prepare()/"INSTALL.txt").read_text(encoding="utf-8"))

    def add_warmup_sources(self):
        self.add_preload_sources()
        ext = "touchdesigner/extensions/ShowControlExt.py"
        self.write(ext, (self.root/ext).read_text(encoding="utf-8") +
                   "def WarmupActive(): pass\ndef Tick(self): self._warmup.step()\n")
        self.record["show_sources"][ext] = self.digest(ext)
        modules = {
            "touchdesigner/scripts/show_readiness.py":
                'labels = ("Warm Up Entire Show", "Cancel Warm-Up", "Open Warm-Up Report")\n',
            "touchdesigner/scripts/show_warmup.py":
                'raise RuntimeError("never execute the archived runtime")\n'
                "class Warmup: pass\ndef _off_air(): pass\ndef on_pulse(): pass\n",
        }
        for path, body in modules.items():
            self.write(path, body)
            self.record["module_sources"][path] = self.digest(path)
        self.write_record()

    def test_warmup_notes_follow_pinned_controls_not_filenames_or_worktree(self):
        self.add_warmup_sources()
        controls = "touchdesigner/scripts/show_readiness.py"
        self.write(controls, 'labels = ("Pre-Show Check", "Cue Warm-up")\n')
        self.record["module_sources"][controls] = self.digest(controls)
        self.write_record()
        self.commit()
        older = self.git("rev-parse", "HEAD")
        self.add_warmup_sources()
        self.commit()
        old_notes = (self.prepare(older)/"INSTALL.txt").read_text(encoding="utf-8")
        self.assertNotIn("Warm Up Entire Show", old_notes)
        self.assertIn("Smart Auto-Preload", old_notes)
        self.write(controls, "# Uncommitted controls without warm-up\n")
        notes = (self.prepare()/"INSTALL.txt").read_text(encoding="utf-8")
        self.assertIn("Pre-Show Check > Warm Up Entire Show", notes)
        self.assertIn("Master and Wall Blackout on", notes)
        self.assertIn("Cancel Warm-Up", notes)
        self.assertIn("Only opening frames", notes)
        self.assertLess(notes.index("Open Warm-Up Report"), notes.index("start Rehearsal Log"))
        self.assertLess(notes.index("start Rehearsal Log"), notes.index("Rehearse Smart Auto-Preload"))

    def test_warmup_notes_require_each_native_source_binding(self):
        for group, path in (
            ("show_sources", "touchdesigner/extensions/ShowControlExt.py"),
            ("module_sources", "touchdesigner/scripts/show_readiness.py"),
            ("module_sources", "touchdesigner/scripts/show_warmup.py"),
        ):
            with self.subTest(missing=path):
                self.add_warmup_sources()
                del self.record[group][path]
                self.write_record()
                self.commit()
                notes = (self.prepare()/"INSTALL.txt").read_text(encoding="utf-8")
                self.assertNotIn("Warm Up Entire Show", notes)

    def test_print_install_checks_the_pinned_archive_without_rewriting_legacy_notes(self):
        self.add_warmup_sources()
        self.add_codex_sources()
        files = {handoff.PACK_SHOW_TOOL, handoff.PACK_SHOW_SOURCE, handoff.SHOW_TRANSFER_TOOL}
        for name in files | handoff.REHEARSAL_REVIEW_FILES | handoff.RECORDED_DANCE_FORCE_FILES:
            self.write(name, "# Bundled tool fixture\n")
        self.commit()
        folder = self.prepare()
        current = (folder/"INSTALL.txt").read_text(encoding="utf-8")
        (folder/"INSTALL.txt").write_text("Original install guidance\n", encoding="utf-8")
        before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()}
        args = ["--revision", "HEAD", "--target", "5090", "--print-install"]
        stdout, stderr = StringIO(), StringIO()
        with patch.object(handoff, "ROOT", self.root), redirect_stdout(stdout):
            self.assertEqual(handoff.main(args), 0)
        self.assertIn("prepare-target", stdout.getvalue())
        self.assertIn("tools/review_rehearsal.py --latest", stdout.getvalue())
        self.assertIn("For cues using recorded Dance Force:", stdout.getvalue())
        self.assertIn("Warm Up Entire Show", stdout.getvalue())
        self.assertIn("Visual Standby", stdout.getvalue())
        self.assertIn("tools/verify_local.py --check-codex-model", stdout.getvalue())
        self.assertLess(current.index("Visual Standby"), current.index("Stop & Save Rehearsal Log"))
        self.assertEqual(current, stdout.getvalue())
        self.assertEqual(before, {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()})
        (folder/"SHA256.txt").write_text("Wrong checksum\n", encoding="utf-8")
        stdout = StringIO()
        with patch.object(handoff, "ROOT", self.root), redirect_stdout(stdout), redirect_stderr(stderr):
            self.assertEqual(handoff.main(args), 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("SHA-256", stderr.getvalue())
