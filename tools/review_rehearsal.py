"""Review saved ImageFX rehearsal logs without opening TouchDesigner."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tdimagefx.errors import ValidationError  # noqa: E402
from tdimagefx.rehearsal_review import load_rehearsal_review  # noqa: E402
from tdimagefx.show_transfer import _probe  # noqa: E402


def _print(line, *, stream=None):
    stream = stream or sys.stdout
    if stream.encoding:
        line = line.encode(stream.encoding, errors="backslashreplace").decode(stream.encoding)
    print(line, file=stream)


def _latest():
    folder = ROOT / ".imagefx" / "rehearsals"
    if _probe(folder, directory=True)[0] == "found":
        candidates = [path for path in folder.glob("rehearsal-*.json") if _probe(path)[0] == "found"]
        if candidates:
            return max(candidates, key=lambda path: (path.stat().st_mtime_ns, path.name))
    raise ValidationError("No local rehearsal log found. In TouchDesigner, use Stop & Save Rehearsal Log first.")


def _value(value, suffix=""):
    if value is None:
        return "not measured"
    return f"{value}{suffix}" if isinstance(value, int) else f"{value:g}{suffix}"


def _cue(row):
    return f"Cue {row['cue_number']:03d} {json.dumps(row['name'], ensure_ascii=False)} (track {row['track']}, attempt {row['attempt']})"


def _text_report(report):
    playback = report["playback"]
    _print(f"Rehearsal Review: {report['target_fps']:g} FPS target ({report['frame_budget_ms']:g} ms/frame), "
           f"{report['duration_s']:g} s captured; {report['cue_attempts']} cue attempts.")
    context = report["initial_context"]
    setup = []
    if context.get("render_width") and context.get("render_height"):
        setup.append(f"{context['render_width']} x {context['render_height']} per panel")
    for key, label in (("output_mode", "output mode"), ("routing", "routing")):
        if context.get(key):
            setup.append(f"{label} {json.dumps(context[key], ensure_ascii=False)}")
    if context.get("master_blackout") is not None:
        setup.append("master blackout " + ("on" if context["master_blackout"] else "off"))
    if setup:
        _print("At capture start: " + "; ".join(setup) + ".")
    _print(f"Overall playback: {_value(playback['timeline_drops'])} timeline drops; "
           f"{_value(playback['over_budget_frames'])} over-budget frames across "
           f"{playback['timing_samples']} timed / {playback['sampled_frames']} sampled frames.")
    _print(f"Frame time: mean {_value(playback['mean_ms'], ' ms')}, worst {_value(playback['worst_ms'], ' ms')}; "
           f"peak GPU memory {_value(playback['peak_gpu_mb'], ' MB')}.")
    for item in report["caveats"]:
        _print(f"[Note] {item}")

    _print("\nPlayback and transitions to investigate")
    if not report["hotspots"]:
        _print("No cue-phase hotspots were observed. This is not a playback certification.")
    for row in report["hotspots"]:
        finding = f": {row['status'].replace('_', ' ')}" if row["cue_error"] else ""
        _print(f"- {_cue(row)}{finding}")
        for phase, stats in row["phases"].items():
            label = {"waiting": "while waiting/preparing", "playing": "while playing (can include transitions)",
                     "transition": row["transition_type"] or "transition"}[phase].replace("_", " ")
            if phase == "transition" and row["from_cue"] is not None:
                label += f" from cue {row['from_cue']:03d}"
            timing = (f"{stats['over_budget_frames']}/{stats['timing_samples']} timed frames over budget, "
                      f"worst {_value(stats['worst_ms'], ' ms')}" if stats['timing_samples'] else "frame time not measured")
            drops = ("timeline drops not measured" if stats['timeline_drops'] is None
                     else f"{stats['timeline_drops']} timeline drops")
            _print(f"  {label}: {drops}, {timing}.")
    if report["hotspot_count"] > len(report["hotspots"]):
        _print(f"Showing {len(report['hotspots'])} of {report['hotspot_count']} flagged attempts.")
    _print("Use the overall row for totals. Overlapping cues and phases can share the same frames.")
    if any(row["cue_error"] for row in report["hotspots"]):
        _print("Resolve explicit cue errors before comparing render performance.")
    if any("transition" in row["phases"] for row in report["hotspots"]):
        _print("Replay flagged cue changes off-air to separate transition load from other running cues.")

    _print("\nGO timing (context, not a fault)")
    for row in report["launch_timing"]:
        _print(f"- {_cue(row)}: configured wait {row['configured_prewait_s']:g} s; "
               f"GO to start {_value(row['request_to_start_ms'], ' ms')}; "
               f"GO to first render {_value(row['request_to_first_render_ms'], ' ms')}.")
    if not report["launch_timing"]:
        _print("No GO timing was measured.")
    elif report["launch_count"] > len(report["launch_timing"]):
        _print(f"Showing {len(report['launch_timing'])} of {report['launch_count']} attempts with GO timing.")
    _print("Wall-clock GO times can include intentional waits and pauses; they are not decode times.")

    _print("\nRecordings (separate from playback)")
    if not report["recording_count"]:
        _print("No recording jobs were observed.")
    else:
        _print(f"Observed encoder drops: {report['observed_encoder_drops']} across {report['recording_count']} recorded jobs.")
    for row in report["recordings"]:
        partial = "; joined mid-recording" if row["preexisting"] else ""
        _print(f"- Job {row['job']}: {row['source']} at {row['fps']:g} FPS, {row['written']} written, "
               f"{row['dropped']} encoder drops, {row['outcome']}{partial}.")
    if report["recording_count"] > len(report["recordings"]):
        _print(f"Showing {len(report['recordings'])} of {report['recording_count']} recording jobs.")
    if report["observed_encoder_drops"]:
        _print("Compare with a pass that does not record before attributing the drops to playback.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?", help="JSON saved by Stop & Save Rehearsal Log")
    parser.add_argument("--latest", action="store_true", help="use the latest saved log in this checkout")
    parser.add_argument("--limit", type=int, default=8, help="maximum entries per section, 1-50 (default: 8)")
    parser.add_argument("--json", action="store_true", help="print the review JSON without writing files")
    args = parser.parse_args(argv)
    if (args.log is None) != args.latest:
        parser.error("choose one log path or --latest")
    try:
        report = load_rehearsal_review(_latest() if args.latest else args.log, limit=args.limit)
    except (ValidationError, OSError, RecursionError) as exc:
        _print(f"Rehearsal Review: {exc}", stream=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _text_report(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
