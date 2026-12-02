"""Prioritize measurements from saved ImageFX rehearsal logs, without playback."""

from __future__ import annotations

import math
from pathlib import Path

from .errors import ValidationError
from .jsonutil import load_json
from .rehearsal import MAX_ATTEMPTS, MAX_RECORDINGS
from .show_transfer import _probe, local_transfer_path


LOG_KIND = "tdimagefx.rehearsal_log"
MAX_LOG_BYTES = 8 * 1024 * 1024
PHASES = ("waiting", "playing", "transition")


def _object(value, label):
    if not isinstance(value, dict):
        raise ValidationError(f"{label} must be an object.")
    return value


def _list(value, label, maximum):
    if not isinstance(value, list) or len(value) > maximum:
        raise ValidationError(f"{label} must be a list of at most {maximum} entries.")
    return value


def _number(value, label, *, integer=False, optional=False, minimum=0, maximum=None):
    if value is None and optional:
        return None
    types = (int,) if integer else (int, float)
    try:
        ok = type(value) in types and math.isfinite(value) and value >= minimum and (maximum is None or value <= maximum)
    except OverflowError:
        ok = False
    if not ok:
        raise ValidationError(f"Invalid numeric value for {label}.")
    return value


def _text(value, label, *, optional=False, maximum=160):
    if value is None and optional:
        return None
    if not isinstance(value, str) or len(value) > maximum:
        raise ValidationError(f"Invalid text value for {label}.")
    return value


def _boolean(value, label):
    if type(value) is not bool:
        raise ValidationError(f"{label} must be true or false.")
    return value


def _frames(value, label):
    row = _object(value, label)
    counts = {key: _number(row.get(key), f"{label}.{key}", integer=True)
              for key in ("sampled_frames", "timing_samples", "drop_samples")}
    metrics = {key: _number(row.get(key), f"{label}.{key}", integer=key in ("over_budget_frames", "timeline_drops"), optional=True)
               for key in ("mean_ms", "worst_ms", "over_budget_frames", "timeline_drops", "peak_gpu_mb")}
    sampled, timed, counted = (counts[key] for key in ("sampled_frames", "timing_samples", "drop_samples"))
    over, drops, worst = (metrics[key] for key in ("over_budget_frames", "timeline_drops", "worst_ms"))
    if (timed > sampled or counted > sampled or (timed == 0) != (over is None) or (timed == 0) != (worst is None)
            or (counted == 0) != (drops is None) or (over is not None and over > timed)):
        raise ValidationError(f"Inconsistent sample coverage for {label}.")
    return dict(counts, **metrics)


def _attempt(value, index):
    label = f"cue attempt {index}"
    row = _object(value, label)
    return dict(attempt=index,
                cue_number=_number(row.get("cue_number"), label + " cue number", integer=True, minimum=1, maximum=1000),
                name=_text(row.get("name"), label + " name"), kind=_text(row.get("kind"), label + " kind"),
                track=_number(row.get("track"), label + " track", integer=True, minimum=1, maximum=3),
                trigger=_text(row.get("trigger"), label + " trigger", optional=True),
                status=_text(row.get("status"), label + " status"),
                transition_type=_text(row.get("transition_type"), label + " transition", optional=True),
                from_cue=_number(row.get("from_cue"), label + " from cue", integer=True, optional=True, minimum=1, maximum=1000),
                configured_prewait_s=_number(row.get("configured_prewait_s"), label + " pre-wait", maximum=86400),
                request_to_start_ms=_number(row.get("request_to_start_ms"), label + " GO to start", optional=True),
                request_to_first_render_ms=_number(row.get("request_to_first_render_ms"), label + " GO to first render", optional=True),
                phases={phase: _frames(row.get(phase), f"{label} {phase}") for phase in PHASES})


def _recorder(value, index):
    label = f"recorder job {index}"
    row = _object(value, label)
    source = _text(row.get("source"), label + " source")
    if source not in ("review", "wall"):
        raise ValidationError(f"Unknown source for {label}.")
    return dict(job=index, source=source, fps=_number(row.get("fps"), label + " fps", minimum=1, maximum=240),
                written=_number(row.get("written"), label + " frames written", integer=True),
                dropped=_number(row.get("dropped"), label + " encoder drops", integer=True),
                outcome=_text(row.get("outcome"), label + " outcome"),
                preexisting=_boolean(row.get("preexisting"), label + " preexisting"))


def _context(value):
    if value is None:
        return {}
    context = _object(value, "initial context")
    if not context:
        return {}
    return dict(output_mode=_text(context.get("output_mode"), "output mode", optional=True),
                routing=_text(context.get("routing"), "routing", optional=True),
                render_width=_number(context.get("render_width"), "render width", minimum=1, integer=True, optional=True),
                render_height=_number(context.get("render_height"), "render height", minimum=1, integer=True, optional=True),
                master_blackout=_boolean(context["master_blackout"], "master blackout") if "master_blackout" in context else None)


def _rank(phase):
    drops, over = phase["timeline_drops"] or 0, phase["over_budget_frames"] or 0
    return bool(drops), drops, over / (phase["timing_samples"] or 1), phase["worst_ms"] or 0, over


def _wall_clock(attempt):
    rendered = attempt["request_to_first_render_ms"]
    return rendered if rendered is not None else attempt["request_to_start_ms"]


def review_rehearsal(document: dict, *, limit: int = 8) -> dict:
    """Return a bounded shortlist; never use intentional timing or stops as faults."""
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValidationError("The shortlist limit must be between 1 and 50.")
    if not isinstance(document, dict) or document.get("kind") != LOG_KIND or type(document.get("schema_version")) is not int or document["schema_version"] != 1:
        raise ValidationError("Choose a saved ImageFX Rehearsal Log (schema 1), not a show file.")
    fps = _number(document.get("target_fps"), "target FPS", minimum=1, maximum=240)
    budget = _number(document.get("frame_budget_ms"), "frame budget", minimum=0.001)
    if abs(budget - 1000 / fps) > 0.00051:
        raise ValidationError("The frame budget does not match the recorded target FPS.")
    playback = _frames(document.get("playback"), "overall playback")
    attempts = [_attempt(row, i) for i, row in enumerate(_list(document.get("cue_attempts"), "Cue attempts", MAX_ATTEMPTS), 1)]
    recordings = [_recorder(row, i) for i, row in enumerate(_list(document.get("recordings"), "Recordings", MAX_RECORDINGS), 1)]
    reason = _text(document.get("end_reason"), "capture end reason", optional=True)
    truncated = _boolean(document.get("limit_reached"), "Capture limit reached")
    context = _context(document.get("initial_context"))

    hotspots, launch = [], []
    for attempt in attempts:
        phases = attempt.pop("phases")
        signals = {name: phase for name, phase in phases.items() if phase["timeline_drops"] or phase["over_budget_frames"]}
        if _wall_clock(attempt) is not None:
            launch.append(attempt)
        failed = attempt["status"] == "error" or attempt["status"].startswith("error_")
        if failed or signals:
            score = (failed, *max((_rank(p) for p in signals.values()), default=(False, 0, 0, 0, 0)))
            hotspots.append((score, dict(attempt, cue_error=failed, phases=signals)))
    hotspots.sort(key=lambda item: item[0], reverse=True)
    launch.sort(key=_wall_clock, reverse=True)
    recordings.sort(key=lambda row: (row["outcome"] == "failed", row["dropped"]), reverse=True)

    caveats = []
    if reason != "operator_stop":
        caveats.append("The capture did not end with a normal Stop & Save; it may be incomplete.")
    if truncated:
        caveats.append("The logger reached its capture limit; later attempts or recordings may be missing.")
    if not playback["sampled_frames"]:
        caveats.append("No playback frames were sampled. Rehearse with a visible off-air feed before judging performance.")
    elif playback["timing_samples"] < playback["sampled_frames"] or playback["drop_samples"] < playback["sampled_frames"]:
        caveats.append("Some playback samples lack timing or drop counts. Missing measurements are not zero.")
    return dict(kind="tdimagefx.rehearsal_review", schema_version=1, target_fps=fps, frame_budget_ms=budget,
                duration_s=_number(document.get("duration_s"), "capture duration"), end_reason=reason,
                initial_context=context, playback=playback, cue_attempts=len(attempts),
                hotspot_count=len(hotspots), hotspots=[row for _, row in hotspots[:limit]],
                launch_count=len(launch), launch_timing=launch[:limit],
                recording_count=len(recordings), recordings=recordings[:limit],
                observed_encoder_drops=sum(row["dropped"] for row in recordings) if recordings else None,
                caveats=caveats)


def load_rehearsal_review(path: Path, *, limit: int = 8) -> dict:
    path = local_transfer_path(path)
    if path.suffix.lower() != ".json":
        raise ValidationError("Choose a saved ImageFX Rehearsal Log JSON file.")
    status, detail = _probe(path)
    if status != "found":
        raise ValidationError(f"Cannot read the local rehearsal log: {detail}")
    return review_rehearsal(load_json(path, max_bytes=MAX_LOG_BYTES), limit=limit)
