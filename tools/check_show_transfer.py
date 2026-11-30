"""Check a local ImageFX Show JSON before moving or rehearsing it on another machine."""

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

from tdimagefx.errors import ValidationError  # noqa: E402
from tdimagefx.show_transfer import check_show_transfer  # noqa: E402


def _print(line: str, *, stream=None) -> None:
    stream = stream or sys.stdout
    if stream.encoding:  # Preserve names on terminals that can display them.
        line = line.encode(stream.encoding, errors="backslashreplace").decode(stream.encoding)
    print(line, file=stream)


def _label(row: dict) -> str:
    if row["cue"] is None:
        return row["area"]
    return f"Cue {row['cue']:03d} {json.dumps(row['name'], ensure_ascii=False)} / {row['area']}"


def _cues(numbers: list[int]) -> str:
    return ", ".join(f"{number:03d}" for number in numbers)


def _text_report(report: dict, include_all: bool) -> None:
    summary = report["summary"]
    _print(f"Show Transfer Check: {json.dumps(report['show_file'], ensure_ascii=False)}")
    _print(f"{summary['cues']} cues; {summary['playback_references']} playback file references; "
           f"{summary['errors']} blockers, {summary['warnings']} warnings.")
    _print(f"Relative cue media base: {json.dumps(str(Path(report['show_file']).parent), ensure_ascii=False)}")
    if any(row["relative_to"] == "library" for row in report["files"]):
        _print(f"Relative projector mask base: {json.dumps(report['library_root'], ensure_ascii=False)}")
    for row in sorted(report["files"] + report["issues"], key=lambda row: (row["cue"] is None, row["cue"] or 0)):
        if not include_all and row["level"] not in ("error", "warning"):
            continue
        role = f" / {row['role']}" if "role" in row else ""
        qualifiers = ", ".join(row[key] for key in ("usage", "status", "portability") if row.get(key))
        qualifiers = f" ({qualifiers})" if qualifiers else ""
        path = f" {json.dumps(row['path'], ensure_ascii=False)}" if row.get("path") else ""
        _print(f"[{row['level'].upper()}] {_label(row)}{role}{qualifiers}:{path} {row['detail']}")
    checks = report["target_checks"]
    _print("\nVerify on the target (not tested here):")
    _print("- Run Pre-Show Check in TouchDesigner to confirm the GPU, power, and render performance.")
    projection = checks["projection"]
    if projection["cues"]:
        outputs = ", ".join(map(str, projection["explicit_outputs"]))
        channels = f" Explicit channels: {outputs}." if outputs else ""
        inherited = " Some cues inherit the machine's show routing." if projection["inherits_routing"] else ""
        _print(f"- Projection: verify display assignment, mapping, and Direct or 2x2 Wall output.{channels}{inherited}")
    if checks["stereo_audio_cues"]:
        _print(f"- Stereo output: select and audition the target device (cues {_cues(checks['stereo_audio_cues'])}).")
    for worker in ("Dance Force", "Dance Puppet"):
        numbers = sorted({item["cue"] for item in checks["live_motion"] if item["worker"] == worker})
        if numbers:
            _print(f"- {worker}: configure the local camera and CUDA worker, then start it explicitly (cues {_cues(numbers)}).")
    _print("This checks paths only; it does not copy files, decode media, or test devices.")
    if summary["errors"]:
        _print("Resolve the file blockers and rerun the check.")
    elif summary["warnings"]:
        _print("No local file blockers; review the warnings before moving the show.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("show_file", type=Path, help="JSON created by Show Control > Save Show")
    parser.add_argument("--library-root", type=Path, default=ROOT,
                        help="checkout used to resolve relative projection mask paths (default: this checkout)")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--all", action="store_true", help="include passing, authoring-only, and inactive references")
    output.add_argument("--json", action="store_true", help="return the full private report as JSON on stdout")
    args = parser.parse_args(argv)
    try:
        report = check_show_transfer(args.show_file, args.library_root)
    except ValidationError as exc:
        _print(f"Show Transfer Check: {exc}", stream=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _text_report(report, args.all)
    return 1 if report["summary"]["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
