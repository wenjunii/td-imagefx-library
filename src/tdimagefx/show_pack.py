"""Create and verify a private playback copy of a saved ImageFX show."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ValidationError
from .jsonutil import load_json
from .paths import rename_directory_with_retry, validate_package_path
from .show import check_show_size, inverse_quad, number, validate_look_media
from .show_transfer import _probe, inspect_show_transfer, inventory_show, load_transfer_show, local_transfer_path


PREVIEW = "preview.show.json"
TARGET = "target.show.json"
MANIFEST = "manifest.json"
PACK_KIND = "tdimagefx.show-pack"
_MEDIA_SUFFIXES = frozenset(".aac .aif .aiff .avi .bmp .dds .dpx .exr .flac .gif .hdr .heic .jpeg .jpg .jp2 .m4a .m4v .mkv .mov .mp3 .mp4 .mpeg .mpg .ogg .opus .png .psd .tga .tif .tiff .wav .webm .webp .wma .wmv".split())
_ROUTING = frozenset({"Routingmode", "Sharedtrack", "Renderwidth", "Renderheight", "Cuemediafit", "Panoramaoverlap",
                      *(f"Output{i}track" for i in (1, 2, 3))})
_OUTPUT_CALIBRATION = """blackout blx bly brightness brx bry cropbottom cropleft cropright croptop
    edgeall edgebottom edgegamma edgeleft edgeright edgetop flipx flipy gamma height maskchannel
    maskenabled maskfeather maskfile maskheight maskinvert maskopacity maskpolygon maskrotate
    maskshape maskwidth maskx masky rotate tlx tly trx try width""".split()
_CALIBRATION = frozenset({"Windowx", "Windowy", "Panoramaoverlap",
                          *(f"Output{i}{name}" for i in (1, 2, 3) for name in _OUTPUT_CALIBRATION)})
_DIGEST = re.compile(r"[0-9a-f]{64}")
_MEDIA_PATH = re.compile(r"media/[0-9]{4,6}\.[a-z0-9]{1,8}")
_PACK_HEADROOM = 1024 * 1024  # Manifest, metadata and small filesystem allocations.


class PackError(ValidationError):
    """The operation would produce an incomplete or misleading show pack."""


@dataclass
class Asset:
    source: Path
    relative: str
    size: int
    modified: int
    references: list[dict] = field(default_factory=list)


@dataclass
class PackPlan:
    output: Path
    library_root: Path
    preview: bytes
    cues: int
    assets: list[Asset]
    omitted: int
    calibration_omitted: int
    target_checks: dict
    errors: list[str]
    warnings: list[str]
    available_bytes: int

    @property
    def required_bytes(self) -> int:
        return sum(a.size for a in self.assets) + len(self.preview) + _PACK_HEADROOM

    def summary(self) -> dict:
        return {"output": str(self.output), "cues": self.cues,
                "playback_references": sum(len(a.references) for a in self.assets),
                "media_files": len(self.assets), "media_bytes": sum(a.size for a in self.assets),
                "preview_bytes": len(self.preview), "required_bytes": self.required_bytes if self.preview else None,
                "available_bytes": self.available_bytes, "uncopied_references": self.omitted,
                "omitted_calibration_controls": self.calibration_omitted,
                "target_checks": self.target_checks, "errors": self.errors, "warnings": self.warnings,
                "assets": [{"source_name": a.source.name, "destination": a.relative, "bytes": a.size,
                            "references": a.references} for a in self.assets]}


def _require_local(path: Path, *, directory: bool = False) -> None:
    status, detail = _probe(path, directory=directory)
    if status != "found":
        raise PackError(f"Cannot use {path.name}: {detail}")


def _available_space(parent: Path) -> int:
    status, detail = _probe(parent, directory=True)
    while status == "missing" and parent != parent.parent:
        parent = parent.parent
        status, detail = _probe(parent, directory=True)
    if status != "found":
        raise PackError(f"Cannot check the pack destination's space: {detail}")
    return shutil.disk_usage(parent).free


def _encode_show(document: dict) -> bytes:
    try:
        data = (json.dumps(document, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
        check_show_size(len(data))
    except (ValueError, RecursionError) as exc:
        raise PackError("The new show cannot be written as a valid, bounded ImageFX show JSON.") from exc
    return data


def _file_context(row: dict) -> str:
    cue = f"Cue {row['cue']:03d}" if row["cue"] is not None else "Projection mapping"
    return f"{cue} / {row.get('role', row['area'])}"


def _set_media(document: dict, row: dict, value: str) -> None:
    node = document["cues"][row["cue"] - 1]
    *parents, key = row["field"]
    for name in parents:
        node = node[name]
    node[key] = value


def _check_file_role(suffix: str, field: str) -> None:
    if field == "Dancecache":
        if suffix != ".json":
            raise PackError("Expected a prepared Dance Force JSON cache.")
    elif suffix not in _MEDIA_SUFFIXES:
        raise PackError("Expected a supported image, video, or audio filename for packing.")


def _asset_source(source: Path, suffix: str) -> tuple[int, int]:
    _require_local(source)
    if suffix == ".json":
        try:
            cache = load_json(source, max_bytes=64 * 1024 * 1024)
        except ValidationError as exc:
            raise PackError("Dance Force cache is not a readable local JSON object.") from exc
        if cache.get("kind") != "tdimagefx.dance-forces.motion" or cache.get("schema_version") != 1:
            raise PackError("Expected a prepared Dance Force v1 cache, not an arbitrary JSON file.")
    info = source.stat()
    if not info.st_size:
        raise PackError("The referenced playback file is empty.")
    return info.st_size, info.st_mtime_ns


def plan_pack(show_file: Path, library_root: Path, name: str) -> PackPlan:
    """Preview a pack without writing files, copying media, or following links."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", name):
        raise PackError("Choose a short lowercase pack name using letters, digits, or hyphens.")
    validate_package_path(name, label="show pack name")
    root = local_transfer_path(library_root)
    output = root / ".imagefx" / "show-packs" / name
    status, detail = _probe(output.parent, directory=True)
    if status not in {"found", "missing"}:
        raise PackError(f"Cannot use the private show-packs folder: {detail}")
    if os.path.lexists(output):
        raise PackError(f"Pack {name!r} already exists; choose a new name.")

    document, report = inspect_show_transfer(show_file, root, include_masks=False)
    original_mapping = document["mapping"]
    document["mapping"] = {key: val for key, val in original_mapping.items() if key in _ROUTING}
    base = Path(report["show_file"]).parent
    by_source: dict[Path, Asset] = {}
    errors = [f"{_file_context(row)}: {row['detail']}" for row in report["issues"] if row["level"] == "error"]
    warnings = []
    omitted = 0
    for row in report["files"]:
        if row["usage"] != "playback":
            if row["status"] == "unset":
                warnings.append(f"{_file_context(row)}: {row['detail']}")
            else:
                # Clear unused/authoring paths in the copy so it never depends
                # on another machine when opening a saved look.
                _set_media(document, row, "")
                omitted += 1
            continue
        if row["status"] != "found":
            errors.append(f"{_file_context(row)}: {row['detail']}")
            continue
        source = Path(os.path.abspath(base / row["path"]))
        try:
            suffix = source.suffix.lower()
            # A file that works for one cue field may be invalid for another.
            _check_file_role(suffix, row["field"][-1])
            asset = by_source.get(source)
            if asset is None:
                size, modified = _asset_source(source, suffix)
                asset = Asset(source, f"media/{len(by_source) + 1:04d}{suffix}", size, modified)
                by_source[source] = asset
        except (PackError, OSError) as exc:
            errors.append(f"{_file_context(row)}: {exc}")
            continue
        _set_media(document, row, asset.relative)
        asset.references.append({key: row[key] for key in ("cue", "area", "role")})
    plan = PackPlan(output, root, _encode_show(document) if not errors else b"", len(document["cues"]), list(by_source.values()),
                    omitted, len(set(original_mapping) - _ROUTING), report["target_checks"], errors, warnings,
                    _available_space(output.parent))
    if not errors and plan.available_bytes < plan.required_bytes:
        errors.append("Not enough free space for the preview, media and manifest.")
    return plan


def _digest(path: Path) -> str:
    _require_local(path)
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _copy(asset: Asset, destination: Path) -> str:
    _require_local(asset.source)
    digest = hashlib.sha256()
    copied = 0
    snapshot = (asset.size, asset.modified)
    with asset.source.open("rb") as source, destination.open("xb") as target:
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode) or (before.st_size, before.st_mtime_ns) != snapshot:
            raise PackError(f"Media changed before packing: {asset.source.name!r}. Run Pack Show again.")
        for block in iter(lambda: source.read(1024 * 1024), b""):
            copied += len(block)
            if copied > asset.size:
                raise PackError(f"Media changed while packing: {asset.source.name!r}. Run Pack Show again.")
            target.write(block)
            digest.update(block)
        after = os.fstat(source.fileno())
    if (after.st_size, after.st_mtime_ns) != snapshot or copied != asset.size:
        raise PackError(f"Media changed while packing: {asset.source.name!r}. Run Pack Show again.")
    return digest.hexdigest()


def _playback_inventory(document: dict, show_file: Path, library_root: Path) -> set[str]:
    report = inventory_show(document, show_file, library_root, include_masks=False)
    for row in report["files"] + report["issues"]:
        if row["level"] == "error":
            raise PackError(f"Packed show failed its file check: {_file_context(row)}: {row['detail']}")
    assets = set()
    for row in report["files"]:
        raw = row["path"]
        if row["usage"] != "playback" or row["portability"] != "relative" or not isinstance(raw, str) or not _MEDIA_PATH.fullmatch(raw):
            if row["status"] == "unset" and row["usage"] != "playback":
                continue  # An explicit blank layer remains transparent.
            raise PackError("The packed preview contains a reference outside its packed playback files.")
        _check_file_role(Path(raw).suffix, row["field"][-1])
        assets.add(raw)
    try:
        for cue in document["cues"]:
            if cue["kind"] == "visual":
                validate_look_media(cue["look"], show_file.parent, active=cue["enabled"])
    except (TypeError, ValueError) as exc:
        raise PackError(f"Packed look failed ImageFX media validation: {exc}") from exc
    return assets


def _verify_file(path: Path, entry: dict) -> None:
    _require_local(path)
    if (type(entry.get("bytes")) is not int or entry["bytes"] <= 0 or path.stat().st_size != entry["bytes"]
            or not isinstance(entry.get("sha256"), str) or not _DIGEST.fullmatch(entry["sha256"])
            or _digest(path) != entry["sha256"]):
        raise PackError(f"Size or SHA-256 mismatch for {path.name!r}.")


def _checked_pack(folder: Path, library_root: Path) -> tuple[Path, dict, dict]:
    folder = local_transfer_path(folder)
    _require_local(folder, directory=True)
    receipt_path, preview = folder / MANIFEST, folder / PREVIEW
    _require_local(receipt_path)
    receipt = load_json(receipt_path, max_bytes=4 * 1024 * 1024)
    if receipt.get("kind") != PACK_KIND or receipt.get("schema_version") != 1 or not isinstance(receipt.get("preview"), dict) or not isinstance(receipt.get("assets"), list):
        raise PackError("Not a supported Show Pack manifest.")
    _verify_file(preview, receipt["preview"])
    _require_local(folder / "media", directory=True)
    paths = set()
    for entry in receipt["assets"]:
        name = entry.get("path") if isinstance(entry, dict) else None
        if (not isinstance(name, str) or not _MEDIA_PATH.fullmatch(name) or name in paths
                or Path(name).suffix not in (_MEDIA_SUFFIXES | {".json"})):
            raise PackError("Unexpected or duplicate media path in the Show Pack manifest.")
        _verify_file(folder / name, entry)
        paths.add(name)
    if {f"media/{path.name}" for path in (folder / "media").iterdir()} != paths:
        raise PackError("The packed media folder does not match the manifest.")
    _, document = load_transfer_show(preview)
    if set(document["mapping"]) - _ROUTING or _playback_inventory(document, preview, library_root) != paths:
        raise PackError("Packed show references do not match the manifest or include projector calibration.")
    return folder, document, receipt


def verify_pack(folder: Path, library_root: Path) -> dict:
    """Verify the transferred preview and media in place, without writes."""
    return _checked_pack(folder, library_root)[2]


def write_pack(plan: PackPlan) -> Path:
    if plan.errors:
        raise PackError("Resolve the playback blockers before creating a pack.", plan.errors)
    parent = plan.output.parent
    status, detail = _probe(parent, directory=True)
    if status not in {"found", "missing"} or os.path.lexists(plan.output):
        raise PackError(f"Cannot create pack without overwriting an existing path: {detail}")
    if _available_space(parent) < plan.required_bytes:
        raise PackError("Not enough free space for the preview, media and manifest.")
    parent.mkdir(parents=True, exist_ok=True)
    _require_local(parent, directory=True)
    with tempfile.TemporaryDirectory(dir=parent, prefix=".pack-") as temporary:
        staging = Path(temporary)
        if staging.resolve().parent != parent.resolve():
            raise PackError("The staging directory escaped the private packs folder.")
        ready = staging / "verified"
        (ready / "media").mkdir(parents=True)
        (ready / PREVIEW).write_bytes(plan.preview)
        assets = [{"path": a.relative, "bytes": a.size, "sha256": _copy(a, ready / a.relative)} for a in plan.assets]
        manifest = {"kind": PACK_KIND, "schema_version": 1, "assets": assets,
                    "preview": {"bytes": len(plan.preview), "sha256": hashlib.sha256(plan.preview).hexdigest()}}
        (ready / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        verify_pack(ready, plan.library_root)
        _require_local(parent, directory=True)
        rename_directory_with_retry(ready, plan.output)
    return plan.output


def _calibration(mapping: dict) -> dict:
    if _CALIBRATION - mapping.keys():
        raise PackError("Save a fresh Show Control JSON on the destination with all three projector calibrations.")
    result = {key: mapping[key] for key in _CALIBRATION}
    try:
        number(result["Panoramaoverlap"], "Panorama Overlap", 0, 0.5)
        for output in (1, 2, 3):
            prefix = f"Output{output}"
            inverse_quad([(number(result[prefix + point + "x"], "corner x", -1, 2),
                           number(result[prefix + point + "y"], "corner y", -1, 2)) for point in ("bl", "br", "tr", "tl")])
            for start, end in (("left", "right"), ("bottom", "top")):
                if number(result[prefix + "crop" + start], "crop start", 0, 1) >= number(result[prefix + "crop" + end], "crop end", 0, 1):
                    raise ValueError(f"Projector {output} has an empty crop.")
    except (OverflowError, ValueError) as exc:
        raise PackError(f"Destination projector calibration is invalid: {exc}") from exc
    return result


def prepare_target_show(folder: Path, calibration_show: Path, library_root: Path, *, write: bool = False) -> Path:
    """Use destination calibration in a new copy; neither input is overwritten."""
    folder, document, _ = _checked_pack(folder, library_root)
    _, reference = load_transfer_show(calibration_show)
    document["mapping"].update(_calibration(reference["mapping"]))
    document["mapping"]["Testpattern"] = False
    output = folder / TARGET
    report = inventory_show(document, output, library_root)
    for row in report["files"]:
        if row["relative_to"] == "library" and (row["level"] == "error" or row["status"] == "invalid"):
            raise PackError(f"Destination mask must be resolved before using this show: {row['role']}: {row['detail']}")
    payload = _encode_show(document)
    if os.path.lexists(output):
        raise PackError(f"{TARGET} already exists. Nothing was replaced.")
    if write:
        # Exclusive create: even a concurrent attempt cannot truncate an input
        # or replace an existing target show. Only remove our incomplete file.
        _require_local(folder, directory=True)
        with output.open("xb") as handle:
            try:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            except BaseException:
                handle.close()
                output.unlink(missing_ok=True)
                raise
    return output
