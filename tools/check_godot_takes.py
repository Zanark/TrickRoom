"""Exercise the actual Godot recorder against an isolated, image-free synthetic TRP1 sender."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
from start_godot import FIXTURE, ROOT, TOOLS, stage_environment

from trickroom.assets.motion import MotionOptions
from trickroom.bridge.godot import load_stage_rig
from trickroom.bridge.studio import BridgeInput, StudioBridge
from trickroom.demo import demo_observation
from trickroom.face_response import FaceResponse
from trickroom.worker_lifetime import WorkerJob


def _index(path: Path) -> int:
    """Check one silent stream, including RIFF lengths, padding and actual frame offsets."""
    data = path.read_bytes()

    def integer(offset):
        return struct.unpack_from("<I", data, offset)[0]

    assert data[:4] == b"RIFF" and integer(4) == len(data) - 8
    assert data[8:16] == b"AVI LIST" and integer(16) == 192 and data[20:28] == b"hdrlavih"
    assert integer(56) == 1 and data[108:116] == b"vidsMJPG"
    frames = integer(48)
    assert frames > 0 and integer(140) == frames
    assert data[220:224] == b"movi"
    index = 220 + integer(216)
    assert data[index : index + 4] == b"idx1" and integer(index + 4) == frames * 16
    assert index + 8 + frames * 16 == len(data)
    cursor = 224
    for i in range(frames):
        tag, flags, offset, size = struct.unpack_from("<4sIII", data, index + 8 + 16 * i)
        assert tag == b"00dc" and flags == 16 and offset + 220 == cursor
        assert data[cursor : cursor + 4] == tag and integer(cursor + 4) == size
        assert data[cursor + 8 : cursor + 10] == b"\xff\xd8"
        cursor += 8 + size + size % 2
    assert cursor == index
    return frames


def verify_movie(shot: dict) -> np.ndarray:
    folder = Path(shot["folder"])
    paths = sorted(folder.glob("*.avi"))
    assert len(paths) == shot["parts"] and not list(folder.glob("*.part"))
    total, changed = 0, 0
    first = None
    for path in paths:
        expected = _index(path)
        capture = cv2.VideoCapture(str(path))
        try:
            assert capture.isOpened() and abs(capture.get(cv2.CAP_PROP_FPS) - 30) < 0.01
            assert capture.get(cv2.CAP_PROP_FRAME_COUNT) == expected
            count = 0
            while True:
                ok, image = capture.read()
                if not ok:
                    break
                assert image.shape == (720, 1280, 3)
                if first is None:
                    first = image.copy()
                changed = max(changed, int(np.sum(cv2.absdiff(first, image).max(axis=2) > 25)))
                count += 1
            assert count == expected
            total += count
        finally:
            capture.release()
    assert total == shot["frames"] and total >= 10 and changed > 500, (total, shot, changed)
    assert 0 < shot["encoded"] <= total
    assert abs(total - math.ceil(shot["elapsed_ms"] * 30 / 1000)) <= 1
    assert first is not None
    return first


def check(output: Path, avatar: Path, headless: bool):
    output.mkdir(parents=True, exist_ok=False)
    rig = load_stage_rig(avatar)
    server = StudioBridge(0, godot_rig=rig)
    command = [
        sys.executable,
        "-B",
        str(TOOLS / "godot.py"),
        "launch",
        str(ROOT / "godot"),
        "--version",
        "4.5.1-stable",
        "--state-dir",
        str(output / "profile"),
        "--",
        "--audio-driver",
        "Dummy",
    ]
    if headless:
        command.append("--headless")
    command += ["--script", "res://tests/check_takes.gd", "--", str(output)]
    job = None
    face = FaceResponse().settings()
    options = MotionOptions(enabled=True, interpolation_delay=0)
    callbacks = ["lost", "found", "video-source", "video-end", "demo", "disconnect"]
    phase = "live"
    start = time.perf_counter()
    try:
        with (output / "native.log").open("xb") as log:
            player = subprocess.Popen(
                command,
                cwd=ROOT,
                env=stage_environment(avatar, rig, server.port),
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            job = WorkerJob(int(player._handle))
            while player.poll() is None:
                now = time.perf_counter()
                assert now - start < 60, (phase, server.status.connection)
                text = (output / "native.log").read_text(encoding="utf-8", errors="replace")
                assert "ERROR:" not in text, text[-1500:]
                if callbacks and (output / callbacks[0]).is_file():
                    phase = callbacks.pop(0)
                    if phase == "disconnect":
                        server.close()
                if phase != "disconnect":
                    # Exercise all source tags without using a camera or saving a real pose.
                    kind = 1 if phase == "demo" else 2 if phase.startswith("video") else 3
                    state = demo_observation(now - start, now)
                    if phase == "lost":
                        state = replace(state, joints=(), world_joints=(), contours=(), face=None)
                    if phase == "video-end":
                        state = None
                    server.publish(BridgeInput(("fixture", kind), kind, state, options, face))
                time.sleep(0.008)
        text = (output / "native.log").read_text(encoding="utf-8", errors="replace")
        assert player.returncode == 0 and not callbacks and "ERROR:" not in text, text[-1600:]
        data = json.loads((output / "report.json").read_text())
        assert data["graphics"] != headless
        media = output / "media"
        assert len(list(media.rglob("*.trtake"))) == 3 and not list(media.rglob("*.part"))
        assert not list((output / "profile").rglob("godot.log"))
        if not headless:
            shots = data["shots"]
            assert [s["label"] for s in shots] == ["live", "file", "demo", "rear", "wide"]
            assert len({s["folder"] for s in shots}) == len(shots)
            assert shots[-1]["elapsed_ms"] == shots[-2]["elapsed_ms"] == data["duration"]
            starts = [verify_movie(s) for s in shots]
            assert cv2.absdiff(starts[-2], starts[-1]).mean() > 3
            clean = cv2.imread(str(output / "clean.png"))
            overlay = cv2.imread(str(output / "overlay.png"))
            hud = cv2.absdiff(overlay, clean).max(axis=2) > 50
            difference = cv2.absdiff(starts[-1], clean)
            assert hud.sum() > 1500 and difference.mean() < 6 and difference[hud].mean() < 10
            print("Five silent shots decoded, including rollover and a HUD-free second pass.")
        assert hashlib.sha256(avatar.read_bytes()).hexdigest() == rig.digest
        print(data)
    finally:
        server.close()
        server.join()
        if job:
            job.close()
            player.wait(timeout=3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--avatar", type=Path, default=FIXTURE)
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    check(args.output.resolve(), args.avatar.resolve(), args.headless)
