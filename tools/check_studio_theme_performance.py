"""Compare native demo responsiveness with a read-only Git Studio baseline."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
import tkinter as tk
import types
from pathlib import Path

from check_ui_responsiveness import distribution

from trickroom.models import default_model_directory
from trickroom.studio import Studio

ROOT = Path(__file__).resolve().parents[1]
VIEWPORT = (720, 520)


def measure(studio_type, theme: str | None, seconds: float) -> dict:
    root = tk.Tk()
    errors, updates, beats, renders = [], [], [], []
    root.report_callback_exception = lambda kind, value, _tb: errors.append(
        f"{kind.__name__}: {value}"
    )
    studio = None
    active = False
    timer = None

    def pump(duration):
        end = time.perf_counter() + duration
        while time.perf_counter() < end:
            started = time.perf_counter()
            root.update()
            assert studio is None or not studio._closing, "Studio closed during measurement"
            if active:
                updates.append((time.perf_counter() - started) * 1000)
            time.sleep(0.002)
        assert not errors, errors

    def heartbeat(expected):
        if active:
            beats.append(max(0, time.perf_counter() - expected) * 1000)
        nonlocal timer
        timer = root.after(16, heartbeat, time.perf_counter() + 0.016)

    try:
        studio = studio_type(root, default_model_directory(), demo=True)
        studio._setup_layout_fitted = True
        root.minsize(1, 1)
        pump(0.3)
        if theme is not None:
            studio.set_theme("dark")
            studio.set_theme(theme)
        for _ in range(4):
            width, height = studio.preview.winfo_width(), studio.preview.winfo_height()
            if (width, height) == VIEWPORT:
                break
            root.geometry(
                f"{root.winfo_width() + VIEWPORT[0] - width}"
                f"x{root.winfo_height() + VIEWPORT[1] - height}"
            )
            pump(0.1)
        assert (studio.preview.winfo_width(), studio.preview.winfo_height()) == VIEWPORT
        pump(1)
        assert studio.runtime is None and studio.demo and studio._photo is not None
        original_render = studio.renderer.render

        def render(*args, **kwargs):
            started = time.perf_counter()
            result = original_render(*args, **kwargs)
            if active:
                assert result.shape[:2] == (VIEWPORT[1], VIEWPORT[0])
                renders.append((time.perf_counter() - started) * 1000)
            return result

        studio.renderer.render = render
        timer = root.after(16, heartbeat, time.perf_counter() + 0.016)
        active = True
        started = time.perf_counter()
        pump(seconds)
        elapsed = time.perf_counter() - started
        active = False
        assert studio.render_worker.error is None
        assert studio.runtime is None and not any(v.get() for v in studio.debug_options.values())
        result = {
            "theme": theme or "legacy",
            "viewport_pixels": VIEWPORT,
            "sample_seconds": elapsed,
            "tk_update_ms": distribution(updates),
            "heartbeat_lateness_ms": distribution(beats),
            "avatar_render_ms": distribution(renders),
            "completed_renderer_calls": len(renders),
            "renderer_calls_per_second": len(renders) / elapsed,
            "callback_errors": errors,
        }
        if theme is not None:
            assets = dict(studio.design.images)
            switches = []
            for name in ("light", "dark") * 3:
                started = time.perf_counter()
                studio.set_theme(name)
                root.update()
                switches.append((time.perf_counter() - started) * 1000)
            assert studio.design.images == assets
            result["cached_theme_switch_ms"] = distribution(switches)
            result["theme_assets_reused"] = True
        return result
    finally:
        active = False
        if timer is not None:
            root.after_cancel(timer)
        for pending in root.tk.call("after", "info"):
            root.after_cancel(pending)
        if studio is not None:
            studio.close()
            studio.render_worker.join(6)
            assert not studio.render_worker.alive
        if root._tclCommands is not None:
            root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-ref", default="HEAD")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=4)
    args = parser.parse_args()
    if not 2 <= args.seconds <= 30:
        parser.error("Choose a bounded 2..30 second sample.")
    revision = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", f"{args.baseline_ref}^{{commit}}"],
        cwd=ROOT,
        text=True,
    ).strip()
    source = subprocess.check_output(
        ["git", "show", f"{revision}:src/trickroom/studio.py"], cwd=ROOT, text=True
    )
    baseline_module = types.ModuleType("trickroom._benchmark_baseline")
    exec(compile(source, f"git:{revision}:studio.py", "exec"), baseline_module.__dict__)
    runs = [
        measure(baseline_module.Studio, None, args.seconds),
        measure(Studio, "light", args.seconds),
        measure(Studio, "dark", args.seconds),
        measure(baseline_module.Studio, None, args.seconds),
    ]
    baseline_p95 = max(run["tk_update_ms"]["p95"] for run in (runs[0], runs[-1]))
    baseline_fps = min(run["renderer_calls_per_second"] for run in (runs[0], runs[-1]))
    for run in runs[1:-1]:
        run["responsiveness_budget_passed"] = (
            run["tk_update_ms"]["p95"] <= max(baseline_p95 * 1.15, baseline_p95 + 2)
            and run["heartbeat_lateness_ms"]["p95"] <= 50
            and run["renderer_calls_per_second"] >= baseline_fps * 0.95
            and run["cached_theme_switch_ms"]["p95"] <= 50
        )
    result = {
        "baseline_commit": revision,
        "baseline_studio_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "input": "Authored demo only; no capture, inference, raw media or recording.",
        "limits": (
            "Same drawable size and current renderer for both shells; native Windows synthetic "
            "heartbeat, not physical input latency, live inference or an absolute maximum-FPS "
            "proof."
        ),
        "budgets": {
            "tk_update_p95_ms": max(baseline_p95 * 1.15, baseline_p95 + 2),
            "heartbeat_p95_ms": 50,
            "cached_theme_switch_p95_ms": 50,
            "minimum_renderer_calls_per_second": baseline_fps * 0.95,
        },
        "runs": runs,
        "passed": all(run["responsiveness_budget_passed"] for run in runs[1:-1]),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    assert result["passed"], "A modern theme exceeded the declared baseline tolerance."


if __name__ == "__main__":
    main()
