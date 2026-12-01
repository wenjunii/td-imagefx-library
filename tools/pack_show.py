"""Plan, create or recheck a private ImageFX show pack without opening TouchDesigner."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tdimagefx.errors import ImageFxError  # noqa: E402
from tdimagefx.show_pack import PREVIEW, plan_pack, prepare_target_show, verify_pack, write_pack  # noqa: E402


def _print(text: str, *, stream=None) -> None:
    stream = stream or sys.stdout
    if stream.encoding:
        text = text.encode(stream.encoding, errors="backslashreplace").decode(stream.encoding)
    print(text, file=stream)


def _show_plan(report: dict) -> None:
    _print(f"{report['cues']} cues; {report['playback_references']} playback references use {report['media_files']} distinct files.")
    _print(f"Media: {report['media_bytes']:,} bytes; preview JSON: {report['preview_bytes']:,} bytes.")
    if report["required_bytes"] is not None:
        _print(f"Estimated space with headroom: {report['required_bytes'] / (1024 * 1024):,.1f} MiB; "
               f"free on the destination volume: {report['available_bytes'] / (1024 * 1024):,.1f} MiB.")
    _print(f"Destination: {report['output']}")
    for asset in report["assets"]:
        cues = sorted({ref["cue"] for ref in asset["references"]})
        _print(f"  {asset['destination']}: {asset['source_name']!r} ({asset['bytes']:,} bytes; "
               f"cues {', '.join(f'{cue:03d}' for cue in cues)})")
    for error in report["errors"]:
        _print(f"[ERROR] {error}")
    for warning in report["warnings"]:
        _print(f"[WARN] {warning}")
    _print(f"Inactive or authoring references left out of copy: {report['uncopied_references']}.")
    _print("Source projector calibration and masks are left out. Treat the preview as off-air only.")
    if report["target_checks"]["live_motion"]:
        _print("Live motion cues still need a separately configured local camera/worker on the target.")


def _write_flag(parser: argparse.ArgumentParser) -> None:
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="create the separate local copy; never replace existing files")
    mode.add_argument("--dry-run", action="store_true", help="show the result without writing (the default)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("pack", help="plan a new playback pack from a saved show JSON")
    pack.add_argument("show_file", type=Path)
    pack.add_argument("--name", required=True, help="new folder name under .imagefx/show-packs/")
    pack.add_argument("--json", action="store_true", help="print the plan or result as local JSON")
    _write_flag(pack)
    verify = commands.add_parser("verify", help="recheck the packed preview and media without extracting or writing")
    verify.add_argument("folder", type=Path)
    target = commands.add_parser("prepare-target", help="make a separate copy using the destination's saved projector calibration")
    target.add_argument("folder", type=Path)
    target.add_argument("--projectors-from", required=True, type=Path, help="Show Control JSON saved on the destination")
    _write_flag(target)
    args = parser.parse_args(argv)
    try:
        if args.command == "pack":
            plan = plan_pack(args.show_file, ROOT, args.name)
            report = plan.summary()
            if args.write and not plan.errors:
                write_pack(plan)
            mode = "blocked" if plan.errors else "created" if args.write else "dry-run"
            if args.json:
                print(json.dumps(dict(report, status=mode), indent=2))
            else:
                _show_plan(report)
                _print("Blocked; nothing written." if plan.errors else f"Verified pack created: {plan.output / PREVIEW}"
                       if args.write else "Dry run only. Add --write to create the verified local copy.")
            return 1 if plan.errors else 0
        if args.command == "verify":
            manifest = verify_pack(args.folder, ROOT)
            _print(f"Verified preview and {len(manifest['assets'])} packed media files. No files changed.")
        else:
            path = prepare_target_show(args.folder, args.projectors_from, ROOT, write=args.write)
            _print(f"{'Created' if args.write else 'Dry run only; would create'}: {path}")
            _print("Rehearse off-air before sending the show to physical outputs.")
    except (ImageFxError, OSError, ValueError, RecursionError) as exc:
        _print(f"Pack Show: {exc}", stream=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
