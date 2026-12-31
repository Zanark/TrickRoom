"""Qualify actual Tk GUI output and a native player, with explicitly synthetic inputs only."""

from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import ImageTk
from ui_capture import capture_own_window

from trickroom.bridge.producer import receive_exact
from trickroom.bridge.protocol import LENGTH, REQUEST, decode
from trickroom.camera import Source
from trickroom.demo import demo_observation
from trickroom.models import default_model_directory
from trickroom.runtime import Runtime, RuntimeStatus
from trickroom.state import Point
from trickroom.studio import Studio

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--player", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--synthetic-preview", action="store_true")
    parser.add_argument(
        "--partial", action="store_true", help="Qualify independent partial rig regions."
    )
    args = parser.parse_args()
    if not args.player.is_file():
        parser.error("Qualify a built native player; this tool installs nothing.")
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    root = tk.Tk()
    studio = Studio(root, default_model_directory(), demo=True)
    studio.crop_demo.set(False)
    studio.unity_port.set(str(port))
    errors = []
    root.report_callback_exception = lambda kind, error, _tb: errors.append(
        f"{kind.__name__}: {error}"
    )
    player = runtime = fixture_worker = None
    stop = threading.Event()
    ui_steps = 0
    checks = []
    import trickroom.studio as studio_module

    original_demo = studio_module.demo_observation
    phase = "full"

    def fixture_demo(t, now, *, cropped=False):
        state = original_demo(t, now, cropped=cropped)
        if phase == "full":
            return state
        visible = (
            set(range(23))
            if phase == "upper-body"
            else {0, 11, 12}
            if phase == "shoulders"
            else set(range(11, 23))
            if phase == "face-loss-arm"
            else set()
        )
        return replace(
            state,
            joints=tuple(
                p if i in visible else replace(p, y=1.2) for i, p in enumerate(state.joints)
            ),
            face=None if phase == "face-loss-arm" else state.face,
            contours=(),
        )

    if args.partial:
        studio_module.demo_observation = fixture_demo

    def pump(seconds=0.1):
        nonlocal ui_steps
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            root.update()
            ui_steps += 1
            time.sleep(0.008)
        assert not errors, errors
        assert not studio._closing, "GUI closed unexpectedly"

    def packet(nonce):
        with socket.create_connection(("127.0.0.1", port), timeout=1) as peer:
            peer.sendall(REQUEST.pack(b"TRQ1", nonce))
            deadline = time.perf_counter() + 0.5
            length = LENGTH.unpack(receive_exact(peer, 4, deadline))[0]
            return decode(receive_exact(peer, length, deadline))

    try:
        pump(0.5)
        assert studio.runtime is None and not any(v.get() for v in studio.debug_options.values())
        assert studio._unity_bridge is None
        studio.show_workspace("Outputs")
        studio.sections["01 / INPUT"].set_expanded(False)
        studio.sections["09 / UNITY OUTPUT"].set_expanded(True)
        studio.unity_button.invoke()
        pump()
        first = packet(1)
        assert all(first.valid) and first.face_valid and first.source_kind == 1
        checks.append("GUI starts explicitly with no capture and serves a complete synthetic rig")
        studio.open_tracking_debug()
        pump(0.4)
        assert set(studio._debug_windows) == {"skeleton", "face"}
        assert not studio.debug_options["input"].get()
        command = [
            str(args.player.resolve()),
            "-batchmode",
            "-force-d3d11",
            "-logFile",
            str(output / "player.log"),
            "--trickroom-qualification",
            str(output / "player.json"),
            "--trickroom-pose-port",
            str(port),
        ]
        if args.synthetic_preview:
            command += ["--trickroom-synthetic-preview", str(output / "synthetic-room.png")]
        if args.partial:
            command += ["--trickroom-partial-qualification"]
        player = subprocess.Popen(command, cwd=ROOT)
        started = time.perf_counter()
        ready = None
        while time.perf_counter() - started < 40 and player.poll() is None:
            pump()
            if studio._unity_bridge.status.packets > 10:
                if ready is None:
                    ready = time.perf_counter()
                if time.perf_counter() - ready > 4:
                    break
        assert ready is not None and player.poll() is None, (
            "Player never became ready: "
            + (output / "player.log").read_text(encoding="utf-8", errors="replace")[-5000:]
        )
        served = studio._unity_bridge.status.packets
        assert served > 10 and studio._unity_bridge.status.connection == "SERVING UNITY"
        if args.synthetic_preview:
            assert capture_own_window(root, output / "synthetic-gui.png")
        if args.partial:
            for partial_phase in ("upper-body", "shoulders", "head-only", "face-loss-arm"):
                phase = partial_phase
                pump(1.5)
                assert player.poll() is None, (output / "player.log").read_text(
                    encoding="utf-8", errors="replace"
                )[-5000:]
            phase = "full"
        studio.unity_button.invoke()
        deadline = time.perf_counter() + 8
        while player.poll() is None and time.perf_counter() < deadline:
            pump()
        assert player.poll() == 0, (output / "player.log").read_text(
            encoding="utf-8", errors="replace"
        )[-5000:]
        player_report = json.loads((output / "player.json").read_text(encoding="utf-8-sig"))
        assert (
            player_report["nativeRenderingQualified"]
            and player_report["cameraIndependent"]
            and player_report["lossCleared"]
            and player_report["errors"] == 0
        )
        if args.partial:
            assert all(
                player_report[name]
                for name in (
                    "upperBodyVisible",
                    "shouldersVisible",
                    "headOnlyVisible",
                    "faceLossArmVisible",
                    "partialHeadMoved",
                    "partialExpressionsApplied",
                )
            )
            checks.append(
                "GUI -> native rendered upper-body, shoulder-only, face-only and face-loss arms; "
                "head rotation/expressions applied; unobserved torso/legs stayed hidden"
            )
        checks.append(
            "native D3D11 player moves, camera stays independent, stopping GUI output clears actor"
        )
        assert studio._unity_bridge is None
        assert set(studio._debug_windows) == {"skeleton", "face"}

        # Exercise the real Runtime publication/debug mailbox without starting its camera or SDK.
        runtime = Runtime(Source("device", 0), default_model_directory())
        studio.runtime, studio.demo = runtime, False
        points = tuple(
            Point(0.5 + 0.11 * np.cos(i * 0.37), 0.2 + 0.14 * np.sin(i * 0.37)) for i in range(478)
        )

        def publish_fixture():
            sequence = 0
            while not stop.wait(1 / 30):
                sequence += 1
                state = demo_observation(sequence / 30, time.perf_counter())
                state = replace(
                    state, sequence=sequence, face=replace(state.face, landmarks=points)
                )
                runtime._publish(state, None, RuntimeStatus("RUNNING"))

        fixture_worker = threading.Thread(
            target=publish_fixture, name="synthetic-fixture", daemon=True
        )
        fixture_worker.start()
        studio.unity_button.invoke()
        pump(0.6)
        fixture = packet(2)
        assert all(fixture.valid) and fixture.face_valid and fixture.session != first.session
        assert runtime.input_preview is None and not runtime.camera.alive
        assert set(studio._debug_photos) == {"skeleton", "face"}
        for name, photo in studio._debug_photos.items():
            pixels = np.array(ImageTk.getimage(photo))
            assert np.mean(np.all(pixels[:, :, :3] == 0, axis=2)) > 0.5
            assert np.any(pixels[:, :, :3] > 40)
            if args.synthetic_preview:
                ImageTk.getimage(photo).save(output / f"synthetic-{name}.png")
        assert "mediapipe" not in sys.modules and not runtime.camera.alive
        checks.append(
            "same image-free Runtime observation feeds rig output, "
            "black skeleton and face diagnostics"
        )
        stop.set()
        fixture_worker.join(1)
        pump(0.8)
        stale = packet(3)
        assert not any(stale.valid) and not stale.face_valid
        pump()
        assert "Last sent rig 0/21" in studio.unity_info.get()
        studio.disconnect()
        pump(0.3)
        assert studio.runtime is None and runtime.input_preview is None
        assert not any(packet(4).valid)
        checks.append(
            "stale/disconnected fixture clears output and diagnostics without fabricated freshness"
        )
        bridge = studio._unity_bridge
        studio.close()
        end = time.perf_counter() + 6
        while (studio.render_worker.alive or bridge.alive) and time.perf_counter() < end:
            root.update()
            time.sleep(0.01)
        assert not studio.render_worker.alive and not bridge.alive
        checks.append("closing GUI stops owned graphics/output workers without a second tracker")
        report = {
            "passed": True,
            "evidence_class": (
                "native GUI/player synthetic test; authored Runtime fixture, not camera evidence"
            ),
            "owner_camera_opened": False,
            "raw_pixels_saved": False,
            "pose_samples_saved": False,
            "callback_errors": errors,
            "ui_pump_steps": ui_steps,
            "player_startup_seconds": round(ready - started, 3),
            "requests_served": served,
            "checks": checks,
            "player": player_report,
        }
        (output / "gui-player.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(report, indent=2))
    finally:
        studio_module.demo_observation = original_demo
        stop.set()
        if fixture_worker is not None:
            fixture_worker.join(1)
        if runtime is not None:
            runtime.stop()
        bridge = studio._unity_bridge
        if bridge is not None:
            bridge.close()
            bridge.join(1.5)
        studio.render_worker.close()
        studio.render_worker.join(6)
        if player is not None and player.poll() is None:
            player.terminate()
            player.wait(timeout=5)
        try:
            root.destroy()
        except tk.TclError:
            pass


if __name__ == "__main__":
    main()
