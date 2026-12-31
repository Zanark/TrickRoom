"""Check the Studio-to-Godot stage on controlled motion and optional public-fixture replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
import time
import tkinter as tk
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
from start_godot import FIXTURE, launch_stage
from verify_stream import EXPECTED_SHA256

import trickroom.studio as ui
from trickroom.bridge.godot import load_stage_rig
from trickroom.demo import demo_observation
from trickroom.models import default_model_directory
from trickroom.worker_lifetime import WorkerJob


def make_replay(image: Path, target: Path) -> None:
    data = image.read_bytes()
    if hashlib.sha256(data).hexdigest() != EXPECTED_SHA256:
        raise ValueError("Use the pinned public fitness fixture only.")
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    writer = cv2.VideoWriter(str(target), cv2.VideoWriter_fourcc(*"MJPG"), 15, frame.shape[1::-1])
    try:
        assert writer.isOpened()
        for _ in range(90):
            writer.write(frame)
    finally:
        writer.release()


def check(args, replay: Path):
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    flags = ["--script", "res://tests/check_stage.gd", "--", str(output)]
    if args.headless:
        flags.insert(0, "--headless")
    if args.previews:
        flags.append("previews")
    if args.fixture:
        make_replay(args.fixture, replay)
        flags.append("inference")
    if args.record_replay:
        flags.append("record-replay")
        original_replay = hashlib.sha256(replay.read_bytes()).digest()
    phase = "initial"
    held = None

    def scripted(_elapsed, now, *, cropped=False):
        nonlocal held
        state = demo_observation(0.0 if phase == "initial" else 0.72, now)
        if phase == "face":
            return replace(state, joints=(), world_joints=(), contours=())
        if phase == "no-face":
            return replace(state, face=None)
        if phase == "stale":
            if held is None:
                held = state
            return held
        return state

    asset = load_stage_rig(args.avatar)
    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda kind, *_: errors.append(kind.__name__)
    ui.demo_observation = scripted
    studio = ui.Studio(root, default_model_directory(), source="0", demo=True, godot_rig=asset)
    job = None
    try:
        assert not studio.runtime and not any(v.get() for v in studio.debug_options.values())
        player = launch_stage(studio, args.avatar, profile=output / "profile", flags=flags)
        job = WorkerJob(int(player._handle))
        phases = ["move", "face", "no-face", "stale", "resume"]
        if args.fixture:
            phases.append("replay")
        phases.append("stop")
        deadline = time.perf_counter() + 85
        while player.poll() is None:
            root.update()
            assert not errors and not studio._closing, (errors, phase)
            assert time.perf_counter() < deadline, (phase, studio.unity_info.get())
            if phases and (output / phases[0]).exists():
                phase = phases.pop(0)
                if phase == "replay":
                    studio.play_test_video(replay)
                elif phase == "stop":
                    studio.unity_button.invoke()
            time.sleep(0.005)
        assert player.returncode == 0 and not phases, (player.returncode, phase)
        result = json.loads((output / "stage.json").read_text())
        assert result["graphics"] != args.headless and result["accepted"] > 5
        assert not list((output / "profile" / "AppData" / "Godot").rglob("godot.log"))
        if args.fixture:
            assert result["fixture_replay"] and studio.runtime.status.face_frames > 0
        if args.record_replay:
            from check_godot_takes import verify_movie

            assert studio.runtime.status.state == "ENDED"
            assert hashlib.sha256(replay.read_bytes()).digest() == original_replay
            media = output / "media"
            assert len(list(media.rglob("*.trtake"))) == 1 and not list(media.rglob("*.part"))
            assert result["take_samples"] > 10
            verify_movie(result["shot"])
        print(result)
    finally:
        ui.demo_observation = demo_observation
        if job:
            job.close()
            player.wait(timeout=3)
        studio.close()
        root.mainloop()
        assert studio.exit_code == 0 and not errors and not studio.render_worker.alive
        assert not studio.runtime or not studio.runtime.alive
        assert not studio._unity_bridge or not studio._unity_bridge.alive
        with args.avatar.open("rb") as original:
            assert hashlib.file_digest(original, "sha256").hexdigest() == asset.digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--avatar", type=Path, default=FIXTURE)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fixture", type=Path)
    parser.add_argument(
        "--record-replay", action="store_true", help="Save and verify the public fixture take/shot"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--headless", action="store_true")
    group.add_argument("--previews", action="store_true")
    args = parser.parse_args()
    if args.record_replay and (not args.fixture or args.headless):
        parser.error("--record-replay requires graphics and --fixture")
    with tempfile.TemporaryDirectory() as folder:
        check(args, Path(folder) / "public.avi")
