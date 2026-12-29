"""Prepare or recheck a local ImageFX checkout ZIP without contacting a target."""

from __future__ import annotations

import argparse
from collections.abc import Collection
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
for search_path in (ROOT, ROOT / "src"):
    if str(search_path) not in sys.path:
        sys.path.insert(0, str(search_path))

from tdimagefx.errors import SecurityError, ValidationError  # noqa: E402
from tdimagefx.jsonutil import load_json  # noqa: E402
from tdimagefx.paths import rename_directory_with_retry, validate_package_path  # noqa: E402
from tools.check_credentials import MAX_FILE_BYTES, scan_entries  # noqa: E402
from tools.task_cleanup import reject_links  # noqa: E402

MAIN_TOE = "TD_ImageFX_Library.toe"
NATIVE_RECORD = "docs/native-validation.json"
BUILDER = "touchdesigner/scripts/build_project.py"
PUBLIC_CONFIG = ".codex/config.toml.example"
LOCAL_CHECKER = "tools/verify_local.py"
MODEL_CHECK = "--check-codex-model"
SHOW_TRANSFER_TOOL = "tools/check_show_transfer.py"
SHOW_TRANSFER_SOURCE = "src/tdimagefx/show_transfer.py"
PACK_SHOW_TOOL = "tools/pack_show.py"
PACK_SHOW_SOURCE = "src/tdimagefx/show_pack.py"
REHEARSAL_REVIEW_TOOL = "tools/review_rehearsal.py"
REHEARSAL_REVIEW_FILES = frozenset((REHEARSAL_REVIEW_TOOL, "src/tdimagefx/rehearsal_review.py",
                                    "src/tdimagefx/rehearsal.py", SHOW_TRANSFER_SOURCE))
RECORDED_DANCE_FORCE_FILES = frozenset((
    "touchdesigner/scripts/dance_forces.py",
    "touchdesigner/scripts/dance_forces_runtime.py",
    "touchdesigner/scripts/dance_forces_math.py",
))
# Older builds have the same paths. Look for the controls and their implementation
# in the ZIP's native-bound sources, without importing code from the handoff.
SHOW_CONTROL_EXT = "touchdesigner/extensions/ShowControlExt.py"
SMART_PRELOAD_MARKERS = {
    "touchdesigner/scripts/build_show_control.py": (b"Smart Auto-Preload", b"Adaptive Preload Budget", b"Visual Standby"),
    SHOW_CONTROL_EXT: (b"def _auto_preload(", b"def _standby_status("),
    "src/tdimagefx/show.py": (b"def automatic_visual(", b"def preload_budget_ms("),
}
WARMUP_MARKERS = {
    SHOW_CONTROL_EXT: (b"def WarmupActive(", b"self._warmup.step("),
    "touchdesigner/scripts/show_readiness.py": (b"Warm Up Entire Show", b"Cancel Warm-Up", b"Open Warm-Up Report"),
    "touchdesigner/scripts/show_warmup.py": (b"class Warmup:", b"def _off_air(", b"def on_pulse("),
}
LOCAL_PARTS = {".git", ".imagefx", ".codex", ".venv", ".embody", "build", "env", "venv", "__pycache__"}
PRIVATE_TYPES = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".mp3", ".wav", ".flac", ".aac",
                 ".onnx", ".safetensors", ".pt", ".pth", ".ckpt"}
GIT_ID = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
SHA256 = re.compile(r"[a-f0-9]{64}")


class HandoffError(ValueError):
    pass


@dataclass(frozen=True)
class _GuideFeatures:
    """Capabilities of the verified ZIP, not the machine preparing it."""

    smart_preload: bool = False
    codex_defaults: bool = False
    show_warmup: bool = False


def _has_model_defaults(data: bytes) -> bool:
    # Old examples may only contain MCP settings. Never echo TOML values.
    try:
        config = tomllib.loads(data.decode("utf-8"))
    except ValueError:
        return False
    return all(isinstance(config.get(key), str) and config[key].strip()
               for key in ("model", "model_reasoning_effort"))


def _git(root: Path, *args: str) -> bytes:
    # No remote operations; never echo Git stderr, which can contain paths or config.
    try:
        # Git archive applies checkout conversion. Use command-local LF defaults
        # and verify blobs afterward so neither conversion nor export attributes
        # can alter the data in a verified handoff.
        return subprocess.check_output(
            ["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", *args],
            cwd=root, stderr=subprocess.DEVNULL, env=dict(os.environ, GIT_NO_LAZY_FETCH="1"),
        )
    except subprocess.CalledProcessError as exc:
        raise HandoffError(f"Local git {args[0]} failed") from exc


def _committed_files(root: Path, commit: str) -> dict[str, str]:
    files, folded = {}, set()
    for item in _git(root, "ls-tree", "-r", "-z", commit).split(b"\0"):
        if not item:
            continue
        metadata, raw_name = item.split(b"\t", 1)
        mode, kind, blob = metadata.decode("ascii").split()
        name = raw_name.decode("utf-8")
        path = validate_package_path(name, label="handoff path")
        if any(character in name for character in '<>"|?*'):
            raise HandoffError(f"Windows-unsafe committed path: {name}")
        lower = name.casefold()
        if mode not in {"100644", "100755"} or kind != "blob" or not GIT_ID.fullmatch(blob):
            raise HandoffError(f"Non-regular committed entry: {name}")
        if lower in folded:
            raise HandoffError(f"Windows-equivalent duplicate path: {name}")
        if name != PUBLIC_CONFIG and (
            LOCAL_PARTS.intersection(part.casefold() for part in path.parts)
            or path.suffix.casefold() in PRIVATE_TYPES
        ):
            raise HandoffError(f"Machine-local file, media or model refused: {name}")
        folded.add(lower)
        files[name] = blob
    if any(ancestor.as_posix() in folded for name in folded for ancestor in PurePosixPath(name).parents):
        raise HandoffError("Windows-equivalent file and directory paths")
    for required in (MAIN_TOE, NATIVE_RECORD, BUILDER, "README.md"):
        if required not in files:
            raise HandoffError(f"Committed handoff is missing {required}")
    return files


def _archive_inventory(archive: zipfile.ZipFile, prefix: str, expected: dict[str, str]):
    entries = {}
    for entry in archive.infolist():
        if not entry.filename.startswith(prefix):
            raise HandoffError("ZIP entry escapes the single project directory")
        name = entry.filename[len(prefix):]
        if entry.is_dir():
            if name:
                validate_package_path(name.rstrip("/"), label="ZIP directory")
            continue
        validate_package_path(name, label="ZIP file")
        if name in entries or stat.S_ISLNK(entry.external_attr >> 16):
            raise HandoffError(f"Duplicate or linked ZIP entry: {name}")
        if entry.file_size > MAX_FILE_BYTES:
            raise HandoffError(f"File exceeds the credential-scan limit: {name}")
        entries[name] = entry
    if entries.keys() != expected.keys():
        raise HandoffError("ZIP inventory does not match the committed tree")
    return entries


def _verify_archive(path: Path, prefix: str, expected: dict[str, str]) -> tuple[dict, int, _GuideFeatures]:
    digests, sizes, record = {}, {}, None
    preload_sources, warmup_sources = set(), set()
    model_example = model_checker = False
    with zipfile.ZipFile(path) as archive:
        for name, entry in _archive_inventory(archive, prefix, expected).items():
            data = archive.read(entry)
            git_hash = hashlib.sha1(usedforsecurity=False) if len(expected[name]) == 40 else hashlib.sha256()
            git_hash.update(f"blob {len(data)}\0".encode("ascii"))
            git_hash.update(data)
            if git_hash.hexdigest() != expected[name]:
                raise HandoffError(f"ZIP data is not the committed blob: {name}")
            findings = scan_entries(((name, data),))
            if findings:
                finding = findings[0]
                raise HandoffError(f"Credential finding: {finding.path}:{finding.line} ({finding.rule})")
            digests[name], sizes[name] = hashlib.sha256(data).hexdigest(), len(data)
            if name in SMART_PRELOAD_MARKERS and all(marker in data for marker in SMART_PRELOAD_MARKERS[name]):
                preload_sources.add(name)
            if name in WARMUP_MARKERS and all(marker in data for marker in WARMUP_MARKERS[name]):
                warmup_sources.add(name)
            if name == PUBLIC_CONFIG:
                model_example = _has_model_defaults(data)
            if name == LOCAL_CHECKER:
                model_checker = all(marker in data for marker in (
                    MODEL_CHECK.encode("ascii"), b"def _check_codex_model(", b"return _check_codex_model()",
                ))
            if name == NATIVE_RECORD:
                try:
                    record = json.loads(data)
                except ValueError as exc:
                    raise HandoffError("Native build record is not valid JSON") from exc

    def require_hash(name, digest):
        if not isinstance(digest, str) or not SHA256.fullmatch(digest) or digests.get(name) != digest:
            raise HandoffError(f"Recorded native hash mismatch: {name}")

    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise HandoffError("Invalid native build record")
    results = record.get("results")
    if not isinstance(results, dict) or any(results.get(k) != 0 for k in
                                           ("builder_errors", "shader_errors", "preview_errors")):
        raise HandoffError("Native build did not record zero errors")
    artifacts, recorded = record.get("artifacts"), set()
    if not isinstance(artifacts, list):
        raise HandoffError("Missing native artifact list")
    for item in artifacts:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or item["path"] in recorded:
            raise HandoffError("Invalid or duplicate native artifact")
        name = item["path"]
        require_hash(name, item.get("sha256"))
        if type(item.get("bytes")) is not int or item["bytes"] != sizes[name]:
            raise HandoffError(f"Recorded native file size mismatch: {name}")
        recorded.add(name)
    native = {name for name in expected if name.endswith(".tox") and
              name.startswith(("touchdesigner/core/", "packages/"))}
    if recorded != native | {MAIN_TOE} or not native:
        raise HandoffError("Native build record does not cover all shipped TOE/TOX files")
    builder = record.get("builder")
    if not isinstance(builder, dict) or builder.get("path") != BUILDER:
        raise HandoffError("Missing native builder binding")
    require_hash(BUILDER, builder.get("sha256"))
    for group in ("show_sources", "module_sources"):
        sources = record.get(group)
        if not isinstance(sources, dict) or not sources:
            raise HandoffError(f"Missing native source bindings: {group}")
        for name, digest in sources.items():
            require_hash(name, digest)
    # Guide capability only: keep existing receipts valid and unchanged.
    features = _GuideFeatures(
        smart_preload=preload_sources == SMART_PRELOAD_MARKERS.keys() and preload_sources.issubset(record["show_sources"]),
        codex_defaults=model_example and model_checker,
        show_warmup=(
            warmup_sources == WARMUP_MARKERS.keys()
            and SHOW_CONTROL_EXT in record["show_sources"]
            and (warmup_sources - {SHOW_CONTROL_EXT}).issubset(record["module_sources"])
        ),
    )
    facts = {"main_toe_sha256": digests[MAIN_TOE], "tracked_files": len(expected)}
    return facts, len(recorded), features


def _archive_name(target: str, commit: str) -> str:
    return f"ImageFX-{target}-{commit[:12]}.zip"


def _instructions(target: str, commit: str, files: Collection[str], *, features: _GuideFeatures = _GuideFeatures()) -> str:
    paths = set(files)
    lines = [
        f"Prepared locally from commit {commit}. Nothing was transferred.", "",
        "Before transfer, recheck this bundle in the original Git checkout:",
        f"  py -3.11 tools/prepare_offline_handoff.py --revision {commit} --target {target} --verify-only", "",
        "When ready, stop playback on the destination and keep its working checkout,",
        "show JSON, media, output mapping, motion workers and machine settings intact.",
        f"Transfer {_archive_name(target, commit)}, SHA256.txt, INSTALL.txt, and handoff.json.",
        "In the transferred folder, check the ZIP in PowerShell before extraction:",
        f"  Get-FileHash -LiteralPath '.\\{_archive_name(target, commit)}' -Algorithm SHA256",
        "Stop if the hash differs from the known source SHA-256.",
        "Extract to a separate folder and keep the entire checkout together.",
    ]
    if {PACK_SHOW_TOOL, PACK_SHOW_SOURCE, SHOW_TRANSFER_SOURCE} <= paths:
        lines += [
            "", "If using a private Pack Show folder:",
            "Copy the complete show pack separately; it is not inside the application ZIP.",
            "Save the destination's working projector calibration to a separate Show Control",
            "JSON before changing checkouts. Keep its original calibration and masks intact.",
            "From the extracted checkout, replace the example paths and run:",
            f'  py -3.11 {PACK_SHOW_TOOL} verify ".imagefx/show-packs/YourShow"',
            f'  py -3.11 {PACK_SHOW_TOOL} prepare-target ".imagefx/show-packs/YourShow" '
            '--projectors-from ".imagefx/shows/TargetCalibration.json"',
            "Resolve relative masks from the extracted checkout. After the dry run passes,",
            "rerun prepare-target with --write. Load target.show.json, not preview.show.json.",
            "Loading the preview in a calibrated session would reset missing calibration controls.",
        ]
    if {SHOW_TRANSFER_TOOL, SHOW_TRANSFER_SOURCE} <= paths:
        lines += [
            "", "If using an ordinary saved show JSON:",
            "In the extracted checkout, run the Show Transfer Check on a target-local",
            "test copy of the show before opening TouchDesigner (replace the example path):",
            f'  py -3.11 {SHOW_TRANSFER_TOOL} ".imagefx/shows/YourShow.json"',
            "Fix file blockers and review warnings. Media and image masks are separate.",
        ]
    lines += [
        "", "Open TD_ImageFX_Library.toe with both blackouts on, audio off and all",
        "physical outputs closed. Load the chosen target-local test copy, then run",
    ]
    if features.show_warmup:
        lines += [
            "Pre-Show Check. Confirm the intended GPU, canvas size and cue routing.",
            "", "Show Control > Pre-Show Check > Warm Up Entire Show (optional, off-air):",
            "For a cold baseline, log a separate first run before warming any cues.",
            "Stop All, finish edits, exports and samples, and stop any active log.",
            "Keep Master and Wall Blackout on, audio off and output windows closed.",
            "Leave the timeline playing but show transport stopped. Start the pass.",
            "Wait for Complete. Cancel Warm-Up keeps partial results; if you cancel,",
            "restart the pass for a full report.",
            "Use Open Warm-Up Report to check canvas sizes and SLOW rows. Resolve",
            "ERROR rows and repeat. SKIP includes disabled, nonvisual and live cues.",
            "Only opening frames are checked. Test sound and live inputs separately.",
            "", "After the pass, start Rehearsal Log. For the opening visual, use",
            "Preload Selected and wait for READY before GO.",
        ]
    else:
        lines.append("Pre-Show Check and Rehearsal Log off-air.")
    if features.smart_preload:
        lines += [
            "", "Rehearse Smart Auto-Preload off-air at the destination's show size and FPS:",
            "Use two consecutive visual cues with manual GO. Keep both blackouts on,",
            "audio off and outputs closed. Start with Smart Auto-Preload off (default).",
            "In Show Control > Transport, turn it on. Leave Adaptive Preload Budget on.",
            "Select the first cue, press Preload Selected, wait for READY, then press GO.",
            "After the fade, watch Visual Standby. Confirm the next cue reaches READY",
            "without starting it. Press GO and check the transition. Repeat the test;",
            "compare first-load and warmed runs for timeline drops in the destination log.",
            "Use Preload Selected for audio, movies with audio enabled and live cameras.",
            "Automatic preparation stops at these cues. For manual operation, turn",
            "Smart Auto-Preload off. No saved show conversion is needed.",
        ]
    if RECORDED_DANCE_FORCE_FILES <= paths:
        lines += [
            "", "For cues using recorded Dance Force:",
            "Keep the prepared motion JSON with the private show or its Pack Show folder.",
            "Playback does not need the original dancer video or another analysis run.",
            "With outputs closed, run a crossfade between two force-enabled cues at the",
            "destination's show canvas size and target FPS. Check that the motion,",
            "glitter and transition look right. Judge timeline drops from this rehearsal",
            "separately from encoder drops; a source-machine benchmark is not a target test.",
        ]
    if REHEARSAL_REVIEW_FILES <= paths:
        lines += [
            "", "After stopping playback and any recording, use Stop & Save Rehearsal Log.",
            "Run Rehearsal Review from the extracted checkout using the destination's log:",
            f"  py -3.11 {REHEARSAL_REVIEW_TOOL} --latest",
            "For a log saved elsewhere, replace --latest with its quoted local JSON path.",
            "A source-machine log is not evidence of target performance. Keep logs private.",
        ]
    lines += [
        "", "Verify the actual projectors, audio and any live workers separately before switching over.",
        "If verification fails, close the new session and reopen the old checkout.",
        "See docs/offline-handoff.md in checkouts that include the handoff tooling.",
    ]
    if features.codex_defaults:
        lines += [
            "", "Optional Codex defaults - skip for TouchDesigner playback:",
            f"Use only the model and model_reasoning_effort values from {PUBLIC_CONFIG}.",
            "In a trusted checkout, add or update those two keys above the first table",
            "in the destination's .codex/config.toml. Preserve its MCP settings.",
            "Do not copy private configuration or enable the example's placeholder paths.",
            "Check the saved settings from the checkout root:",
            f"  py -3.11 {LOCAL_CHECKER} {MODEL_CHECK}",
            "This checks the file, not model availability or the active session.",
        ]
    return "\n".join(lines) + "\n"


def _handoff_location(root: Path, revision: str, target: str) -> tuple[Path, str, Path]:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", target):
        raise HandoffError("Target must be a short lowercase label, e.g. 5090")
    validate_package_path(target, label="target")
    root = root.resolve(strict=True)
    commit = _git(root, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode("ascii").strip()
    if not GIT_ID.fullmatch(commit):
        raise HandoffError("Git did not return a single committed revision")
    output = root / "build" / "handoffs" / target / commit[:12]
    reject_links(root, output)
    return root, commit, output


def _checksum(archive: Path) -> str:
    with archive.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _receipt(archive: Path, commit: str, target: str, checksum: str, facts: dict, native_count: int) -> dict:
    return dict(status="prepared_local_only", source_commit=commit, target=target, archive=archive.name,
                archive_sha256=checksum, archive_bytes=archive.stat().st_size,
                native_artifacts_verified=native_count, target_runtime_validated=False, **facts)


def prepare_handoff(root: Path, revision: str, target: str) -> Path:
    """Publish a local, complete handoff directory or leave none on failure."""
    root, commit, output = _handoff_location(root, revision, target)
    if os.path.lexists(output):
        raise HandoffError(f"Handoff already exists: {output}")
    expected = _committed_files(root, commit)
    try:
        _git(root, "check-ignore", "--quiet", "--no-index", "--", output.relative_to(root).as_posix())
    except HandoffError as exc:
        raise HandoffError("Handoff destination must be Git-ignored") from exc
    parent = output.parent
    parent.mkdir(parents=True, exist_ok=True)
    reject_links(root, parent)
    if not parent.resolve(strict=True).is_relative_to(root / "build"):
        raise HandoffError("Handoff output escapes the build directory")
    label = _archive_name(target, commit)
    prefix = f"td-imagefx-library-{output.name}/"
    with tempfile.TemporaryDirectory(prefix=".handoff-", dir=parent) as temp:
        stage = Path(temp) / "ready"
        stage.mkdir()
        archive = stage / label
        _git(root, "archive", "--format=zip", "--prefix=" + prefix, "--output=" + str(archive), commit)
        facts, native_count, features = _verify_archive(archive, prefix, expected)
        checksum = _checksum(archive)
        report = _receipt(archive, commit, target, checksum, facts, native_count)
        (stage / "SHA256.txt").write_text(f"{checksum} *{label}\n", encoding="utf-8")
        instructions = _instructions(target, commit, expected.keys(), features=features)
        (stage / "INSTALL.txt").write_text(instructions, encoding="utf-8")
        (stage / "handoff.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        reject_links(root, output)
        rename_directory_with_retry(stage, output)
    return output


def _checked_handoff(root: Path, revision: str, target: str) -> tuple[Path, str, dict[str, str], _GuideFeatures]:
    root, commit, output = _handoff_location(root, revision, target)
    if not output.is_dir():
        raise HandoffError(f"No prepared handoff at {output}; nothing was created")
    archive = output / _archive_name(target, commit)
    checksum_file = output / "SHA256.txt"
    receipt_file = output / "handoff.json"
    files = (archive, checksum_file, receipt_file, output / "INSTALL.txt")
    if {path.name for path in output.iterdir()} != {path.name for path in files}:
        raise HandoffError("Expected exactly the ZIP, SHA256.txt, INSTALL.txt, and handoff.json")
    for path in files:
        reject_links(root, path)
        if not stat.S_ISREG(path.lstat().st_mode):
            raise HandoffError(f"Expected a regular handoff file: {path.name}")
    try:
        receipt = load_json(receipt_file, max_bytes=4096)
    except ValidationError as exc:
        raise HandoffError("handoff.json must be a valid, bounded JSON object with unique keys") from exc
    identifiers = (receipt.get("source_commit"), receipt.get("target"), receipt.get("archive"))
    if identifiers != (commit, target, archive.name):
        raise HandoffError("handoff.json does not match the requested revision, target and ZIP name")
    if type(receipt.get("archive_bytes")) is not int or receipt["archive_bytes"] != archive.stat().st_size:
        raise HandoffError("ZIP size does not match handoff.json")
    if checksum_file.stat().st_size > 512:
        raise HandoffError("SHA256.txt is larger than expected")
    checksum = _checksum(archive)
    if checksum_file.read_text(encoding="utf-8").strip() != f"{checksum} *{archive.name}":
        raise HandoffError("ZIP SHA-256 or filename does not match SHA256.txt")
    if checksum != receipt.get("archive_sha256"):
        raise HandoffError("ZIP SHA-256 does not match handoff.json")
    expected = _committed_files(root, commit)
    facts, native_count, features = _verify_archive(archive, f"td-imagefx-library-{output.name}/", expected)
    expected_receipt = _receipt(archive, commit, target, checksum, facts, native_count)
    if json.dumps(receipt, sort_keys=True) != json.dumps(expected_receipt, sort_keys=True):
        raise HandoffError("handoff.json does not match the verified archive metadata")
    return output, commit, expected, features


def verify_handoff(root: Path, revision: str, target: str) -> Path:
    """Recheck an existing bundle against a pinned local Git revision, without writes."""
    return _checked_handoff(root, revision, target)[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True, help="Local Git commit or ref to pin")
    parser.add_argument("--target", required=True, help="Short label, e.g. 5090 (not a network address)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-only", action="store_true", help="recheck the existing local bundle without changing it")
    mode.add_argument("--print-install", action="store_true", help="verify and print current install guidance without rewriting the bundle")
    args = parser.parse_args(argv)
    action = verify_handoff if args.verify_only else prepare_handoff
    try:
        if args.print_install:
            _, commit, files, features = _checked_handoff(ROOT, args.revision, args.target)
            print(_instructions(args.target, commit, files.keys(), features=features), end="")
            return 0
        output = action(ROOT, args.revision, args.target)
    except (ValueError, OSError, SecurityError, zipfile.BadZipFile) as exc:
        print(f"Handoff not {'verified' if args.verify_only or args.print_install else 'prepared'}: {exc}", file=sys.stderr)
        return 1
    print(f"{'Verified' if args.verify_only else 'Prepared'} locally: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
