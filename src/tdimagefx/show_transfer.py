"""Inventory saved show dependencies without opening TouchDesigner or its media."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any

from .errors import ValidationError
from .jsonutil import load_json
from .show import FLOW_MODULES, MAX_SHOW_BYTES, MODULE_TOGGLES, composition_activity, cue_output_channels, validate_show


FLOW_LABELS = dict(zip(FLOW_MODULES, ("Ink Dream Flow", "Ink Brush Flow", "Ink Radial Flow")))
PUPPET_RENDER = {"both": "Renderfile", "fan": "Fanrenderfile", "chain": "Chainrenderfile"}
MASK_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".exr"}


def _share_or_device(value: str) -> bool:
    return value.replace("\\", "/").startswith("//")


def _platform_specific_relative(path: Path, raw: str) -> bool:
    return not path.is_absolute() and bool(path.anchor or PureWindowsPath(raw).anchor
                                           or (os.name != "nt" and "\\" in raw))


def _remote_drive(path: Path) -> bool:
    if os.name != "nt":
        return False
    import ctypes

    return ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(path.anchor)) == 4  # DRIVE_REMOTE


def _probe(path: Path, *, directory: bool = False) -> tuple[str, str]:
    """Inspect a file or directory without traversing local links or remote drives."""
    if _remote_drive(path):
        return "unchecked", "Mapped network drive; verify it separately."
    try:
        for part in (*reversed(path.parents), path):
            info = part.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return "unchecked", "Link, junction, or reparse point was not followed."
    except (FileNotFoundError, NotADirectoryError):
        return "missing", "File was not found here."
    except (OSError, ValueError):
        return "unchecked", "Could not inspect this path."
    if directory:
        return ("found", "Directory exists here.") if stat.S_ISDIR(info.st_mode) else ("invalid", "Expected a directory.")
    if not stat.S_ISREG(info.st_mode):
        return "invalid", "Expected a file, not a directory or special entry."
    return "found", "File exists here; contents were not opened."


def _escapes_base(path: Path) -> bool:
    depth = 0
    for part in path.parts:
        depth += -1 if part == ".." else 1
        if depth < 0:
            return True
    return False


@dataclass(frozen=True)
class _Cue:
    number: int
    name: str


class _Inventory:
    def __init__(self, show_file: Path, library_root: Path):
        self.show_file = show_file
        self.library_root = library_root
        self.files: list[dict[str, Any]] = []
        self.issues: list[dict[str, Any]] = []
        self.live: list[dict[str, Any]] = []
        self.probes: dict[Path, tuple[str, str]] = {}

    @staticmethod
    def location(cue: _Cue | None, area: str) -> dict[str, Any]:
        return {"cue": cue.number if cue else None, "name": cue.name if cue else None, "area": area}

    def issue(self, cue: _Cue | None, area: str, detail: str, active: bool) -> None:
        self.issues.append({**self.location(cue, area), "detail": detail, "level": "error" if active else "info"})

    def group(self, data: dict, key: str, cue: _Cue, area: str, active: bool) -> dict:
        value = data.get(key, {})
        if not isinstance(value, dict):
            self.issue(cue, area, f"{key} must be an object; its references could not be checked.", active)
            return {}
        return value

    def path_status(self, raw: str, base: Path, *, mask: bool) -> tuple[str, str, str]:
        if _share_or_device(raw):
            return "unchecked", "network_or_device", "Network share or device path was not contacted."
        path = Path(raw)
        if _platform_specific_relative(path, raw):
            return "unchecked", "platform_specific", "Drive-relative, root-relative, or foreign path; verify it on the target."
        portability = "absolute" if path.is_absolute() else "outside_base" if _escapes_base(path) else "relative"
        if mask and path.suffix.lower() not in MASK_SUFFIXES:
            return "invalid", portability, "Projection masks require PNG, JPEG, BMP, TIFF, or EXR images."
        target = base / path
        if target not in self.probes:
            self.probes[target] = _probe(target)
        found, detail = self.probes[target]
        return found, portability, detail

    def file(self, cue: _Cue | None, area: str, role: str, raw: Any, usage: str, *, field: tuple[str, ...],
             mask: bool = False, missing_selection: bool = False) -> None:
        """Report one role, including blanks only when the active selection needs one."""
        required = usage == "playback"
        if isinstance(raw, str) and not raw.strip():
            if not (required or missing_selection):
                return
            raw, status, portability = None, "unset", None
            detail = "No file selected; this layer will be transparent." if missing_selection else "No file selected."
        elif (not isinstance(raw, str) or len(raw) > 4096 or "://" in raw
              or any(ord(c) < 32 or 0x7f <= ord(c) <= 0x9f or 0xd800 <= ord(c) <= 0xdfff for c in raw)):
            raw, status, portability = None, "invalid", None
            detail = "Expected a local file path; the invalid value is not shown."
        else:
            if mask:
                raw = raw.strip()  # The mask loader strips whitespace; other roles preserve it.
            base = self.library_root if mask else self.show_file.parent
            status, portability, detail = self.path_status(raw, base, mask=mask)
        if required and status != "found":
            level = "error"
        elif required and portability == "absolute":
            level, detail = "warning", "Absolute path; copy the media and relink it on the target."
        elif required and portability == "outside_base":
            level, detail = "warning", "Relative path leaves its base folder; preserve the layout or relink it."
        elif missing_selection:
            level = "warning"
        else:
            level = "ok" if required else "info"
        self.files.append({**self.location(cue, area), "role": role, "usage": usage, "path": raw, "field": list(field),
                           "relative_to": "library" if mask else "show", "status": status,
                           "portability": portability, "level": level, "detail": detail})

    def layer_files(self, cue, area, controls, files, active, roles, file_modes, field):
        for prefix, label in roles:
            selected = controls.get(prefix + "source", "auto")
            enabled = active[prefix]
            raw = files.get(prefix + "file", "")
            if selected not in file_modes:
                self.issue(cue, area, f"{label} has an unrecognized source selection.", enabled)
            has_path = not isinstance(raw, str) or bool(raw.strip())
            uses_file = enabled and has_path and selected in ("auto", "file")
            blank_file = enabled and selected == "file" and not has_path
            # Auto with a blank field falls back to its input. An explicit File
            # with an empty field is transparent but does not fail native GO.
            self.file(cue, area, label, raw, "playback" if uses_file else "inactive",
                      field=field + (prefix + "file",), missing_selection=blank_file)

    def scan_look(self, cue: _Cue, area: str, look: dict, active: bool, *, field=("look",)) -> None:
        modules = self.group(look, "modules", cue, area, active)
        toggles = self.group(look, "toggles", cue, area, active)
        layer_on = active and toggles.get("Layercompositeenabled", False)
        layer = self.group(modules, "layer_composite", cue, area, layer_on)
        self.layer_files(cue, area, layer, self.group(look, "layer_files", cue, area, layer_on),
                         {"Backdrop": layer_on, "Top": layer_on},
                         (("Backdrop", "Layer Composite / Backdrop"), ("Top", "Layer Composite / Top")),
                         ("auto", "file", "effects", "second", "transparent", "effects_a", "effects_b"),
                         field + ("layer_files",))

        force = self.group(look, "force_files", cue, area, active)
        for module, label in FLOW_LABELS.items():
            on = active and toggles.get(MODULE_TOGGLES[module], False)
            controls = self.group(modules, module, cue, area, on)
            on = on and controls.get("Danceenabled", False)
            source = controls.get("Dancesource", "recorded")
            files = self.group(force, module, cue, area, on)
            role = f"{label} / Dance Force"
            if on and source == "live":
                self.live.append({**self.location(cue, area), "worker": "Dance Force", "role": role})
            elif source not in ("recorded", "live"):
                self.issue(cue, area, f"{role} has an unrecognized motion source.", on)
            recorded = on and source == "recorded"
            self.file(cue, area, f"{role} cache", files.get("Dancecache", ""), "playback" if recorded else "inactive",
                      field=field + ("force_files", module, "Dancecache"))
            self.file(cue, area, f"{role} source video", files.get("Dancevideo", ""), "authoring" if recorded else "inactive",
                      field=field + ("force_files", module, "Dancevideo"))

        on = active and toggles.get("Dancepuppetenabled", False)
        puppet = self.group(modules, "dance_puppet", cue, area, on)
        files = self.group(look, "puppet_files", cue, area, on)
        source = puppet.get("Sourcemode", "recorded")
        characters = puppet.get("Characters", "both")
        if on and source == "live":
            self.live.append({**self.location(cue, area), "worker": "Dance Puppet", "role": "Dance Puppet"})
        elif source not in ("recorded", "live"):
            self.issue(cue, area, "Dance Puppet has an unrecognized motion source.", on)
        if characters not in tuple(PUPPET_RENDER):
            self.issue(cue, area, "Dance Puppet has an unrecognized character selection.", on)
        recorded = on and source == "recorded"
        for selection, name in PUPPET_RENDER.items():
            self.file(cue, area, f"Dance Puppet / {selection} RGBA movie", files.get(name, ""),
                      "playback" if recorded and characters == selection else "inactive",
                      field=field + ("puppet_files", name))
        for name, label in (("Dancevideo", "source video"), ("Motioncache", "motion data"),
                            ("Characterprofile", "character profile")):
            self.file(cue, area, f"Dance Puppet / {label}", files.get(name, ""), "authoring" if on else "inactive",
                      field=field + ("puppet_files", name))

        branches = self.group(look, "branches", cue, area, active)
        if field != ("look",):
            if branches or "composition_files" in look or "image_composition" in modules:
                self.issue(cue, area, "Nested A/B composition is not supported.", active)
            return
        composition = self.group(modules, "image_composition", cue, area, active)
        order = look.get("order", [])
        try:
            if not isinstance(order, list):
                raise ValueError("Invalid workflow order")
            activity = composition_activity({"modules": {"layer_composite": layer, "image_composition": composition},
                                             "toggles": toggles, "order": order}, active)
        except (TypeError, ValueError):
            self.issue(cue, area, "Cannot resolve independent A/B sources. Check that Two-Image Composition precedes Layer Composite.", active)
            activity = {"A": False, "B": False}
        self.layer_files(cue, area, composition, self.group(look, "composition_files", cue, area, any(activity.values())),
                         activity, (("A", "Two-Image Composition / A"), ("B", "Two-Image Composition / B")),
                         ("auto", "file", "input", "transparent"), field + ("composition_files",))
        for name, prefix in (("a_effects", "A"), ("b_effects", "B")):
            if name in branches:
                area = f"Effects {prefix}"
                child = self.group(branches, name, cue, area, activity[prefix])
                self.scan_look(cue, area, child, activity[prefix], field=field + ("branches", name))

    def report(self, document: dict, *, include_masks=True) -> dict[str, Any]:
        visuals, stereo = [], []
        outputs: set[int] = set()
        inherits_routing = False
        for number, cue in enumerate(document["cues"], 1):
            context = _Cue(number, cue["name"])
            kind, enabled, raw = cue["kind"], cue["enabled"], cue["source"]
            visual = enabled and kind == "visual"
            audio = enabled and kind == "audio"
            if visual:
                visuals.append(number)
                channels = cue_output_channels(cue)
                if channels is None:
                    inherits_routing = True
                else:
                    outputs.update(channels)
            if audio or (visual and cue["movie_audio"] and raw):
                stereo.append(number)
            self.file(context, "Cue", "Audio media" if kind == "audio" else "Cue source media",
                      raw, "playback" if audio or (visual and raw) else "inactive", field=("source",))
            if cue["look"]:
                self.scan_look(context, "Main look", cue["look"], visual)

        if include_masks:
            mapping = document["mapping"]
            for output in (1, 2, 3):
                prefix = f"Output{output}"
                active = mapping.get(prefix + "maskenabled", False) and mapping.get(prefix + "maskshape") == "image"
                key = prefix + "maskfile"
                self.file(None, "Projection mapping", f"Projector {output} / Image mask", mapping.get(key, ""),
                          "playback" if active else "inactive", mask=True, field=("mapping", key))

        rows = self.files + self.issues
        return {"schema_version": 1, "show_file": str(self.show_file), "library_root": str(self.library_root),
                "summary": {"cues": len(document["cues"]), "file_references": len(self.files),
                            "playback_references": sum(row["usage"] == "playback" for row in self.files),
                            "errors": sum(row["level"] == "error" for row in rows),
                            "warnings": sum(row["level"] == "warning" for row in rows)},
                "files": self.files, "issues": self.issues,
                "target_checks": {"projection": {"cues": visuals, "explicit_outputs": sorted(outputs),
                                                 "inherits_routing": inherits_routing},
                                  "stereo_audio_cues": stereo, "live_motion": self.live}}


def local_transfer_path(path: Path) -> Path:
    if _platform_specific_relative(path, os.fspath(path)):
        raise ValidationError("Use a path native to this machine, starting in a known folder (not drive-relative).")
    absolute = Path.cwd() / path
    if _share_or_device(os.fspath(absolute)):
        raise ValidationError("Use a local show file and ImageFX checkout, not a network share or device path.")
    return absolute


def load_transfer_show(show_file: Path) -> tuple[Path, dict[str, Any]]:
    show_file = local_transfer_path(show_file)
    if show_file.suffix.lower() != ".json":
        raise ValidationError("Choose a saved ImageFX show JSON file.")
    status, detail = _probe(show_file)
    if status != "found":
        raise ValidationError(f"Cannot check the show JSON: {detail}")
    try:
        document = validate_show(load_json(show_file, max_bytes=MAX_SHOW_BYTES))
    except (ValueError, OverflowError, RecursionError) as exc:
        raise ValidationError("Cannot validate the saved ImageFX show document.") from exc
    return show_file, document


def inspect_show_transfer(show_file: Path, library_root: Path, *, include_masks: bool = True):
    show_file, document = load_transfer_show(show_file)
    report = inventory_show(document, show_file, library_root, include_masks=include_masks)
    return document, report


def inventory_show(document: dict, show_file: Path, library_root: Path, *, include_masks: bool = True):
    """Check a validated show against the folders it will use at playback."""
    return _Inventory(show_file, local_transfer_path(library_root)).report(document, include_masks=include_masks)


def check_show_transfer(show_file: Path, library_root: Path) -> dict[str, Any]:
    """Check a saved show in place. Only the JSON is read; media is stat'ed."""
    return inspect_show_transfer(show_file, library_root)[1]
