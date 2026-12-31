"""Single-client loopback pull snapshots; one request outstanding, no backlog playback."""

from __future__ import annotations

import json
import math
import socket
import time
import uuid
from collections import deque

import numpy as np

from trickroom.assets.gltf import load_asset
from trickroom.assets.motion import MotionOptions
from trickroom.assets.retarget import AvatarInstance
from trickroom.bridge.protocol import LENGTH, REQUEST, Packet, encode
from trickroom.bridge.rig import RigBinding, sample_asset
from trickroom.camera import Source
from trickroom.credentials import load_defaults
from trickroom.demo import demo_observation
from trickroom.face_response import FaceResponse
from trickroom.runtime import Runtime


def receive_exact(connection, count: int, deadline: float) -> bytes:
    result = bytearray()
    while len(result) < count:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            raise TimeoutError("Loopback request deadline expired.")
        connection.settimeout(min(remaining, 0.1))
        try:
            chunk = connection.recv(count - len(result))
        except TimeoutError:
            continue
        if not chunk:
            raise ConnectionError("Loopback peer closed.")
        result.extend(chunk)
    return bytes(result)


class PoseProducer:
    def __init__(self, instance, *, kind=1, face_response=False, motion=None, started=None):
        self.instance = instance
        self.binding = RigBinding(instance)
        self.kind = kind
        self.started = time.perf_counter() if started is None else started
        self.face = FaceResponse()
        self.face.enabled = face_response
        self.options = motion or MotionOptions(enabled=True, interpolation_delay=0)
        self.instance.configure_motion(self.options)
        self.generation = None
        self.session = uuid.uuid4().bytes
        self.sequence = 0
        self.sample_sequence = self.source_generation = 0
        self.source_time = 0.0

    def snapshot(self, state, now, request, *, face_settings=None):
        begin = time.perf_counter()
        if state is not None and (
            not math.isfinite(state.captured_at)
            or not math.isfinite(state.completed_at)
            or state.captured_at > now
            or state.completed_at > now
        ):
            raise ValueError("Invalid internal observation clock.")
        if state is not None and self.generation != state.generation:
            self.instance.reset_calibration()
            self.face.reset()
            self.generation = state.generation
        if face_settings is not None:
            self.face.configure(face_settings)
        fresh = state is not None and state.age(now) <= 0.6
        if fresh:
            state = self.face.apply(state, now)
            evaluation = self.instance.evaluate_pose(state, now)
            face_valid = state.face is not None
            rotations, valid, morphs = self.binding.pose(evaluation, face_valid)
        else:
            self.instance.reset_calibration()
            self.face.apply(None, now)
            face_valid = False
            rotations = tuple(tuple(n["rotation"]) for n in self.binding.manifest["nodes"])
            valid = (0,) * len(rotations)
            morphs = (0.0,) * len(self.binding.channels)
        if state is not None:
            self.sample_sequence = state.sequence
            self.source_generation = state.generation
            self.source_time = (
                state.media_time
                if state.media_time is not None
                else max(0, state.captured_at - self.started)
            )
        self.sequence += 1
        elapsed = time.perf_counter() - begin
        return Packet(
            self.session,
            self.binding.digest,
            self.source_generation,
            self.sequence,
            request,
            self.sample_sequence,
            self.source_time,
            state.age(now) + elapsed if state is not None else 1.0,
            elapsed * 1000,
            self.kind,
            face_valid,
            rotations,
            valid,
            morphs,
        )


def run(args) -> int:
    if bool(args.demo) == bool(args.unity_source):
        raise ValueError("Unity bridge requires exactly --demo or explicit --unity-source.")
    if (
        args.render_video
        or args.headless
        or args.snapshot
        or args.download_models
        or args.validate_avatar
        or args.avatar_mode != "live"
        or args.relax_missing
        or args.start_seconds
        or args.clean_output
        or args.render_size != (960, 720)
    ):
        raise ValueError("Unity bridge is strict live posing, separate from preview/export modes.")
    if args.avatar_profile and not args.avatar:
        raise ValueError("--avatar-profile requires an explicit --avatar.")
    if not 1 <= args.unity_port <= 65535 or not 1 <= args.unity_rate <= 60:
        raise ValueError("Unity port must be 1..65535 and rate 1..60.")
    outputs = [p.resolve() for p in (args.unity_rig, args.report) if p]
    if len(set(outputs)) != len(outputs) or any(p.exists() for p in outputs):
        raise ValueError("Unity manifest/report outputs must be distinct new files.")
    source = None
    if args.unity_source:
        credentials = load_defaults()
        source = Source.parse(args.unity_source, credentials.username, credentials.password)
    asset = (
        load_asset(
            args.avatar,
            args.avatar_profile
            or (
                args.avatar.with_suffix(".trickroom.json")
                if args.avatar.with_suffix(".trickroom.json").is_file()
                else None
            ),
        )
        if args.avatar
        else sample_asset()
    )
    started = time.perf_counter()
    producer = PoseProducer(
        AvatarInstance(asset),
        kind=1 if args.demo else 2 if source.kind == "file" else 3,
        face_response=args.face_response,
        motion=MotionOptions(
            enabled=args.rig_motion,
            space=args.rig_space,
            interpolation_delay=0,
            constrain_limbs=args.rig_constraints,
        ),
        started=started,
    )
    if args.unity_rig:
        args.unity_rig.parent.mkdir(parents=True, exist_ok=True)
        with args.unity_rig.open("x", encoding="utf-8") as output:
            json.dump(producer.binding.document, output, indent=2, allow_nan=False)
            output.write("\n")
    runtime = None
    timing = deque(maxlen=4096)
    packets = failures = packet_bytes = 0
    result = 0
    deadline = started + (args.seconds if args.seconds is not None else 10.0)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(("127.0.0.1", args.unity_port))
            listener.listen(1)
            listener.settimeout(0.1)
            if source is not None:
                runtime = Runtime(
                    source, args.models, args.rotate, args.tracking_size, reconnect=False
                )
                runtime.start()
            print(
                f"TRP1 ready on loopback port {args.unity_port}; "
                f"{'SYNTHETIC DEMO' if args.demo else 'EXPLICIT INPUT'}; no recording.",
                flush=True,
            )
            next_send = started
            while time.perf_counter() < deadline:
                if runtime and runtime.status.state in ("ERROR", "ENDED"):
                    result = 2 if runtime.status.state == "ERROR" else 0
                    break
                try:
                    connection, peer = listener.accept()
                except TimeoutError:
                    continue
                with connection:
                    if peer[0] != "127.0.0.1":
                        continue
                    connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    while time.perf_counter() < deadline:
                        if runtime and runtime.status.state in ("ERROR", "ENDED"):
                            break
                        try:
                            request = receive_exact(
                                connection, REQUEST.size, min(deadline, time.perf_counter() + 0.5)
                            )
                            magic, nonce = REQUEST.unpack(request)
                            if magic != b"TRQ1":
                                raise ValueError("Invalid snapshot request.")
                        except (OSError, ValueError):
                            failures += 1
                            break
                        wait = next_send - time.perf_counter()
                        if wait > 0:
                            time.sleep(min(wait, max(0, deadline - time.perf_counter())))
                        if time.perf_counter() >= deadline:
                            break
                        now = time.perf_counter()
                        state = (
                            demo_observation(now - started, now, cropped=args.demo_cropped)
                            if args.demo
                            else runtime.observation
                        )
                        # Pose/contract failures are producer errors, not malformed peer requests.
                        packet = producer.snapshot(state, now, nonce)
                        payload = encode(packet)
                        try:
                            connection.settimeout(min(0.1, max(0.001, deadline - now)))
                            connection.sendall(LENGTH.pack(len(payload)) + payload)
                            timing.append(packet.processing_ms)
                            packets += 1
                            packet_bytes = len(payload)
                            next_send = time.perf_counter() + 1 / args.unity_rate
                        except OSError:
                            failures += 1
                            break
    finally:
        if runtime is not None:
            runtime.stop()
            runtime.join()
            if runtime.alive or runtime.status.forced_shutdown:
                result = 2
    report = {
        "mode": "synthetic-demo"
        if args.demo
        else "reference-replay"
        if source.kind == "file"
        else "explicit-live",
        "packets": packets,
        "packet_bytes": packet_bytes,
        "protocol_version": 1,
        "peer_failures": failures,
        "producer_pose_ms_p50": float(np.percentile(timing, 50)) if timing else None,
        "producer_pose_ms_p95": float(np.percentile(timing, 95)) if timing else None,
        "timing_window_max_samples": 4096,
        "elapsed_seconds": time.perf_counter() - started,
        "shutdown_complete": runtime is None or not runtime.alive,
        "raw_pixels_saved": False,
        "pose_samples_saved": False,
        "sensor_latency_measured": False,
        "native_unity_qualified": False,
        "exit_code": result,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open("x", encoding="utf-8") as output:
            json.dump(report, output, indent=2)
            output.write("\n")
    print(json.dumps(report, indent=2))
    return result
