"""Run every TD ImageFX live validator from one TouchDesigner Textport call.

Use a disposable development harness because several validators temporarily
change rack selections and module parameters.  Every validator restores its
own state in a ``finally`` block, and this runner never saves the project.

Run from TouchDesigner's Textport, replacing the checkout path::

    script = r"C:/path/to/td-imagefx-library/touchdesigner/scripts/validate_live_suite.py"
    scope = dict(globals())
    scope.update({"__file__": script, "__name__": "__main__"})
    exec(compile(open(script, encoding="utf-8").read(), script, "exec"), scope)

Copying the Textport globals is intentional: the rendered-pixel validators use
TouchDesigner-provided names such as ``op``, ``app``, ``root``, ``textDAT``,
and ``glslTOP``.
"""

from __future__ import annotations

import json
import hashlib
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_ROOT = PROJECT_ROOT / "touchdesigner" / "scripts"
REPORT_PATH = PROJECT_ROOT / "build" / "envoy-validation" / "live-suite.json"

VALIDATORS = (
    ("live_project", "validate_live_project.py"),
    ("module_bindings", "validate_module_bindings.py"),
    ("control_surface", "validate_control_surface.py"),
    ("output_resolution", "validate_output_resolution.py"),
    ("source_media", "validate_source_media.py"),
    ("rack_selection", "validate_rack_selection.py"),
    ("ink_flow", "validate_ink_flow_module.py"),
    ("random_particles", "validate_particle_module.py"),
    ("glitch_fusion", "validate_glitch_fusion_module.py"),
    ("color_adjustment", "validate_color_adjustment_module.py"),
    ("motion_studio", "validate_motion_studio_module.py"),
    ("reference_video_modules", "validate_reference_video_modules.py"),
    ("ink_dream_flow", "validate_ink_dream_flow.py"),
    ("ink_brush_flow", "validate_ink_brush_flow.py"),
    ("ink_radial_flow", "validate_ink_radial_flow.py"),
    ("motion_controls", "validate_motion_controls.py"),
    ("layer_composite", "validate_layer_composite.py"),
    ("final_crop", "validate_final_crop.py"),
    ("color_composition", "validate_color_composition.py"),
    ("workflow", "validate_workflow.py"),
    ("all_effect_parameters", "validate_all_effect_parameters.py"),
    ("show_control", "validate_show_control.py"),
    ("cue_interpolation", "validate_cue_interpolation.py"),
    ("show_navigation", "validate_show_navigation.py"),
    ("wall_output", "validate_wall_output.py"),
    ("output_mode", "validate_output_mode.py"),
    ("projector_review", "validate_projector_review.py"),
    ("projection_mapping", "validate_projection_mapping.py"),
    ("projection_resets", "validate_projection_mapping.py", "validate_resets"),
    ("projection_polygon", "validate_projection_polygon.py"),
)


def _run_validator(name, filename, entry_point="validate"):
    script_path = SCRIPT_ROOT / filename
    if not script_path.is_file():
        raise RuntimeError("Missing live validator: {}".format(script_path))

    scope = dict(globals())
    scope.update(
        {
            "__file__": str(script_path),
            "__name__": "_tdimagefx_live_suite_{}".format(name),
        }
    )
    source = script_path.read_text(encoding="utf-8")
    exec(compile(source, str(script_path), "exec"), scope)
    validator = scope.get(entry_point)
    if not callable(validator):
        raise RuntimeError("{} does not expose {}()".format(filename, entry_point))

    started = time.perf_counter()
    result = validator(write_report=True)
    if not isinstance(result, dict):
        raise RuntimeError("{} returned a non-dictionary report".format(filename))
    failed_checks = [
        key for key, value in result.get("checks", {}).items() if value is not True
    ]
    summary = {
        "name": name,
        "script": filename,
        "entry_point": entry_point,
        "ok": result.get("ok") is True and bool(result.get("checks")) and not failed_checks,
        "failed_checks": failed_checks,
        "generated_at": result.get("generated_at"),
        "duration_seconds": round(time.perf_counter() - started, 3),
        "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "check_count": len(result.get("checks", {})),
    }
    if not summary["ok"]:
        details = result.get("details") or {}
        error = result.get("error") or (details.get("error") if isinstance(details, dict) else None)
        if error:
            summary["error"] = str(error)
    return summary


def _require_safe_session(demo):
    """Fail before any parameter changes if the operator is using the show."""
    if demo is None:
        raise RuntimeError("ImageFX demo is missing")
    show, wall = demo.op("show_control"), demo.op("wall_output")
    if show is None or wall is None:
        raise RuntimeError("Build Show Control and Wall Output before the control audit")
    ext = show.ext.ShowControlExt
    if ext.engine.state != "stopped" or ext._look_edit is not None:
        raise RuntimeError("Stop All and finish/cancel the look draft before QA")
    if hasattr(ext, "WarmupActive") and ext.WarmupActive():
        raise RuntimeError("Wait for Warm Up Entire Show to finish before QA")
    if show.par.Audioenabled or not show.par.Masterblackout or not wall.par.Blackout:
        raise RuntimeError("Disarm audio and enable show/wall blackouts before QA")
    runtime = show.op("show_output_mode")
    if runtime is None:
        raise RuntimeError("Install Output Mode before the control audit")
    if any(window is not None and window.isOpen for window in runtime.module.windows(show)):
        raise RuntimeError("Close all physical output windows before QA")
    if show.fetch("imagefx_export_job", None, search=False):
        raise RuntimeError("Finish/cancel video export or wall recording before QA")
    if demo.fetch("imagefx_deferred_controls_running", False):
        raise RuntimeError("Wait for the deferred control audit to finish before another audit")


def validate(write_report=True):
    """Run the complete live suite, continue after failures, and summarize it."""

    demo = op("/project1/imagefx_demo")
    _require_safe_session(demo)
    workflow = demo.op("workflow").module if demo is not None and demo.op("workflow") is not None else None
    if workflow is None:
        return _validate_default_order(write_report)
    saved_order = workflow.current(demo)
    crop = demo.par.Finalcropenabled
    saved_crop = (crop.val, crop.expr, crop.mode)
    try:
        workflow.apply_order(demo, list(workflow.DEFAULT_ORDER))
        crop.val = False
        return _validate_default_order(write_report)
    finally:
        workflow.apply_order(demo, saved_order)
        crop.val, crop.expr, crop.mode = saved_crop


def _validate_default_order(write_report):
    """Legacy module tests expect default neighbors; preserve user ordering."""

    results = []
    for specification in VALIDATORS:
        name, filename = specification[:2]
        entry_point = specification[2] if len(specification) == 3 else "validate"
        print("[validate_live_suite] Running {}...".format(name))
        try:
            result = _run_validator(name, filename, entry_point)
        except Exception as error:
            result = {
                "name": name,
                "script": filename,
                "entry_point": entry_point,
                "ok": False,
                "failed_checks": [],
                "error": "{}: {}".format(type(error).__name__, error),
                "traceback": traceback.format_exc(),
            }
        results.append(result)
        print(
            "[validate_live_suite] {}: {}".format(
                name, "PASS" if result["ok"] else "FAIL"
            )
        )

    report = {
        "schema_version": 1,
        "project_id": "td-imagefx-library",
        "validator": "live-suite",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ok": all(item["ok"] for item in results),
        "validator_count": len(results),
        "validators": results,
    }
    if write_report:
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return report


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2, sort_keys=True))
