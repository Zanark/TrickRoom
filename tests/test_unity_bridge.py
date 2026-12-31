import json
import socket
import struct
import subprocess
import sys
import time
from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from glb_helpers import FIXTURE

from trickroom.assets.animation import global_transforms
from trickroom.assets.gltf import load_asset
from trickroom.assets.math3d import compose, matrix_quaternion, quaternion_matrix
from trickroom.assets.motion import MotionOptions
from trickroom.assets.retarget import AvatarInstance, PoseEvaluation, retarget
from trickroom.bridge.producer import PoseProducer, receive_exact
from trickroom.bridge.protocol import (
    HEADER,
    LENGTH,
    MAX_PACKET,
    REQUEST,
    SequenceGate,
    decode,
    encode,
    useful_age,
)
from trickroom.bridge.rig import RigBinding, sample_asset, unity_quaternion
from trickroom.bridge.studio import BridgeInput, BridgeStatus, StudioBridge
from trickroom.camera import Camera, Source
from trickroom.cli import main
from trickroom.demo import demo_observation
from trickroom.face_response import CHANNELS, FaceResponse
from trickroom.graphics_worker import GraphicsStatus
from trickroom.studio import Studio

ROOT = Path(__file__).resolve().parents[1]


def packet():
    return PoseProducer(AvatarInstance(sample_asset()), started=10).snapshot(
        demo_observation(1, 11), 11, 42
    )


@pytest.mark.parametrize("motion", [False, True])
def test_pre_skin_evaluation_has_cpu_geometry_parity_without_double_motion(monkeypatch, motion):
    asset = load_asset(FIXTURE)
    instance = AvatarInstance(asset)
    instance.configure_motion(MotionOptions(enabled=motion, interpolation_delay=0))
    state = demo_observation(1, 11)
    import trickroom.assets.retarget as module

    original = module.deform
    calls = []

    def deform(*args):
        calls.append(True)
        return original(*args)

    monkeypatch.setattr(module, "deform", deform)
    pose = instance.evaluate_pose(state, 11)
    assert not calls
    expected = original(asset, pose.globals, pose.morphs)
    evaluated = instance.evaluate(state, 11)
    assert len(calls) == 1
    assert instance.evaluate(state, 11) is evaluated
    assert instance.evaluate_pose(state, 11) is pose
    assert len(instance.motion.history) == int(motion)
    assert evaluated.globals is pose.globals
    assert evaluated.active == pose.active
    for a, b in zip(expected, evaluated.primitives, strict=True):
        np.testing.assert_allclose(a.positions, b.positions)
        np.testing.assert_allclose(a.normals, b.normals)
    if not motion:
        raw, morphs, active = retarget(asset, state)
        np.testing.assert_allclose(pose.globals, raw)
        assert pose.active == active
        assert pose.morphs.keys() == morphs.keys()


def test_parent_local_reflection_preserves_full_fk_with_nonidentity_rest_and_scale():
    asset = sample_asset()
    # Non-identity parent/rest orientation, and authored metre translations with uniform scale.
    q = matrix_quaternion(quaternion_matrix((0.2, 0.4, -0.1, 0.9)))
    asset.nodes = tuple(replace(n, rotation=q.copy(), scale=np.ones(3) * 1.1) for n in asset.nodes)
    asset.rest_globals = global_transforms(asset, {})
    instance = AvatarInstance(asset)
    binding = RigBinding(instance)
    globals_ = global_transforms(
        asset,
        {
            i: {"rotation": matrix_quaternion(quaternion_matrix((0.1 * (i + 1), 0.2, 0.3, 1)))}
            for i in range(len(asset.nodes))
        },
    )
    pose = PoseEvaluation(globals_, {4: np.zeros(12)}, set(asset.bones), "live")
    rotations, valid, _ = binding.pose(pose, True)
    reflected = np.diag((-1, 1, 1, 1))
    converted = []
    for i, node in enumerate(binding.manifest["nodes"]):
        local = compose(node["position"], rotations[i], node["scale"])
        world = converted[node["parent"]] @ local if node["parent"] >= 0 else local
        converted.append(world)
        np.testing.assert_allclose(world, reflected @ globals_[i] @ reflected, atol=1e-6)
    assert all(valid)
    np.testing.assert_allclose(
        quaternion_matrix(unity_quaternion(q)),
        reflected[:3, :3] @ quaternion_matrix(q) @ reflected[:3, :3],
    )


def test_binding_rejects_nonuniform_scale_and_changed_live_translation():
    asset = sample_asset()
    asset.nodes = (replace(asset.nodes[0], scale=np.array((1.0, 2, 1))), *asset.nodes[1:])
    with pytest.raises(ValueError, match="uniform"):
        RigBinding(AvatarInstance(asset))
    instance = AvatarInstance(sample_asset())
    binding = RigBinding(instance)
    pose = instance.evaluate_pose(demo_observation(1, 11), 11)
    pose.globals[0, 0, 3] += 0.2
    with pytest.raises(ValueError, match="translations"):
        binding.pose(pose, True)


def test_bridge_never_deforms_and_strictly_clears_cropped_face_stale_and_generations(monkeypatch):
    def forbidden(*_args):
        raise AssertionError("Bridge must not CPU-deform or open a camera.")

    monkeypatch.setattr("trickroom.assets.retarget.deform", forbidden)
    monkeypatch.setattr(Camera, "start", forbidden)
    producer = PoseProducer(AvatarInstance(sample_asset()), started=10, face_response=True)
    state = demo_observation(1, 11)
    initial = producer.snapshot(state, 11, 1)
    assert initial.face_valid and all(initial.valid)
    lost = producer.snapshot(replace(demo_observation(1.1, 11.1, cropped=True), face=None), 11.1, 2)
    roles = producer.binding.roles
    assert lost.valid[roles.index("hand_left")]  # upper-body availability survives cropping
    for role in ("foot_left", "foot_right", "eye_left", "eye_right"):
        assert not lost.valid[roles.index(role)]
    assert not lost.face_valid and not any(lost.morphs)
    stale = producer.snapshot(state, 12, 3)
    assert not stale.face_valid and not any(stale.valid) and not any(stale.morphs)
    assert stale.source_age >= 1
    absent = producer.snapshot(None, 12.1, 4)
    assert absent.source_time == stale.source_time
    assert absent.sample_sequence == stale.sample_sequence
    reset = producer.snapshot(
        replace(demo_observation(0, 12.2), generation=1, media_time=0), 12.2, 5
    )
    assert reset.generation == 1 and reset.source_time == 0
    assert len(producer.instance.motion.history) == 1
    bad = replace(state, captured_at=float("nan"))
    with pytest.raises(ValueError, match="clock"):
        producer.snapshot(bad, 12.3, 6)


def test_face_rotation_and_gaze_do_not_reorient_body():
    state = demo_observation(1, 11)
    changed = replace(
        state,
        face=replace(state.face, yaw=-42, expression=replace(state.face.expression, gaze_x=-0.8)),
    )
    a = PoseProducer(AvatarInstance(sample_asset()), started=10).snapshot(state, 11, 1)
    b = PoseProducer(AvatarInstance(sample_asset()), started=10).snapshot(changed, 11, 1)
    assert a.rotations[:4] == b.rotations[:4]
    assert a.rotations[4] != b.rotations[4]
    assert a.morphs != b.morphs


@pytest.mark.parametrize("motion", [False, True])
@pytest.mark.parametrize("visible", [set(range(23)), {0, 11, 12}, set()])
def test_partial_head_and_arms_keep_independent_eligibility_without_hips(motion, visible):
    state = demo_observation(1, 11)
    state = replace(
        state,
        joints=tuple(p if i in visible else replace(p, y=1.2) for i, p in enumerate(state.joints)),
    )
    producer = PoseProducer(
        AvatarInstance(sample_asset()),
        started=10,
        motion=MotionOptions(enabled=motion, interpolation_delay=0),
    )
    p = decode(encode(producer.snapshot(state, 11, 1)))
    roles = producer.binding.roles
    active = {role for role, valid in zip(roles, p.valid, strict=True) if valid}
    expected = {"head", "eye_left", "eye_right"}
    if visible:
        expected.add("neck")
    if len(visible) > 3:
        expected.update(
            {
                "upper_arm_left",
                "lower_arm_left",
                "hand_left",
                "upper_arm_right",
                "lower_arm_right",
                "hand_right",
            }
        )
    assert active == expected
    assert p.face_valid and any(p.morphs)
    lost_face = producer.snapshot(replace(state, face=None, sequence=state.sequence + 1), 11, 2)
    assert not lost_face.face_valid and not any(lost_face.morphs)
    assert not lost_face.valid[roles.index("eye_left")]
    assert not lost_face.valid[roles.index("eye_right")]
    stale = producer.snapshot(state, 12, 3)
    assert not any(stale.valid) and not stale.face_valid and not any(stale.morphs)


@pytest.mark.parametrize("nonidentity_rest", [False, True])
def test_partial_binding_rebases_child_against_invisible_rest_ancestors(nonidentity_rest):
    asset = sample_asset()
    if nonidentity_rest:
        rest = matrix_quaternion(quaternion_matrix((0.3, 0.2, -0.1, 1)))
        asset.nodes = tuple(
            replace(n, rotation=rest.copy(), scale=np.ones(3) * 1.1) for n in asset.nodes
        )
        asset.rest_globals = global_transforms(asset, {})
    instance = AvatarInstance(asset)
    binding = RigBinding(instance)
    globals_ = global_transforms(
        asset,
        {
            0: {"rotation": matrix_quaternion(quaternion_matrix((0.2, 0.4, 0.1, 1)))},
            4: {"rotation": matrix_quaternion(quaternion_matrix((0.1, -0.3, 0.2, 1)))},
            5: {"rotation": matrix_quaternion(quaternion_matrix((-0.2, 0.1, 0.3, 1)))},
        },
    )
    pose = PoseEvaluation(globals_, {4: np.zeros(12)}, {"head", "upper_arm_left"}, "live")
    rotations, valid, _ = binding.pose(pose, False)
    reflected = np.diag((-1, 1, 1, 1))
    converted = []
    for i, node in enumerate(binding.manifest["nodes"]):
        local = compose(node["position"], rotations[i], node["scale"])
        world = converted[node["parent"]] @ local if node["parent"] >= 0 else local
        converted.append(world)
        if valid[i]:
            np.testing.assert_allclose(
                world[:3, :3], (reflected @ globals_[i] @ reflected)[:3, :3], atol=1e-6
            )
        else:
            assert rotations[i] == tuple(node["rotation"])
    assert sum(valid) == 2 and not valid[0]


def test_wire_rejects_truncation_oversize_version_nonfinite_validity_and_expression_loss():
    payload = encode(packet())
    assert len(payload) == 509
    assert decode(payload).request == 42
    for size in range(len(payload)):
        with pytest.raises(ValueError):
            decode(payload[:size])
    with pytest.raises(ValueError):
        decode(payload + bytes(MAX_PACKET))
    mutations = [
        (0, b"FAIL"),
        (4, struct.pack("<H", 2)),
        (6, struct.pack("<H", 255)),
        (8, bytes(16)),
        (24, bytes(32)),
        (60, bytes(8)),
        (84, struct.pack("<d", float("nan"))),
        (92, struct.pack("<f", -1)),
        (96, struct.pack("<f", float("inf"))),
        (100, struct.pack("<H", 257)),
        (HEADER.size, struct.pack("<f", float("nan"))),
        (HEADER.size, struct.pack("<4f", 0, 0, 0, 0)),
        (HEADER.size + 16, b"\2"),
        (len(payload) - 4, struct.pack("<f", 2)),
        (6, struct.pack("<H", 1)),  # nonzero expression weights without face validity
    ]
    for offset, replacement in mutations:
        corrupt = bytearray(payload)
        corrupt[offset : offset + len(replacement)] = replacement
        with pytest.raises(ValueError):
            decode(corrupt)


def test_connection_gate_rejects_reorder_old_session_and_clock_origin_confusion():
    first = packet()
    for changed in (
        replace(first, sequence=0),
        replace(first, session=bytes(range(16))),
        replace(first, rig=b"x" * 32),
        replace(first, generation=0, source_time=0),
        replace(first, sample_sequence=0),
        replace(first, source_kind=2),
        replace(first, rotations=first.rotations[:-1]),
    ):
        gate = SequenceGate()
        gate.accept(first, 42, 0.01)
        with pytest.raises(ValueError):
            gate.accept(changed, 42, 0.01)
    for delay in (-1, float("nan"), float("inf"), 0.201):
        with pytest.raises(ValueError):
            SequenceGate().accept(first, 42, delay)
    with pytest.raises(ValueError):
        SequenceGate().accept(first, 41, 0.01)
    gate = SequenceGate()
    gate.accept(first, 42, 0.01)
    newer = replace(
        first, sequence=first.sequence + 1, generation=1, sample_sequence=1, source_time=0
    )
    gate.accept(newer, 42, 0.01)
    with pytest.raises(ValueError):
        gate.accept(replace(first, sequence=newer.sequence + 1), 42, 0.01)
    # A new connection can accept a new incarnation, but the old connection cannot.
    SequenceGate().accept(replace(first, session=b"s" * 16), 42, 0.01)
    assert useful_age(
        replace(first, source_time=999999, source_age=0.05), 0.02, 10, 10.1
    ) == pytest.approx(0.17)


@pytest.mark.parametrize("raises", [False, True])
def test_explicit_no_reconnect_stops_after_first_camera_attempt(monkeypatch, raises):
    camera = Camera(Source("device", 999), reconnect=False)
    attempts = []

    def attempt():
        attempts.append(True)
        if raises:
            raise OSError("fixture failure")

    monkeypatch.setattr(camera, "_read_native", attempt)
    camera._run()
    assert len(attempts) == 1 and camera.status.reconnects == 0
    assert camera.status.state == "ERROR"
    assert Camera(Source("device", 999)).reconnect is True


def test_cli_requires_explicit_source_and_preserves_output(monkeypatch, tmp_path):
    monkeypatch.setenv("TRICKROOM_CAMERA_URL", "http://example.invalid/never-open")
    monkeypatch.setenv("KARDBOARD_CAMERA_URL", "http://example.invalid/never-open")
    assert main(["--unity-bridge", "--seconds", ".01"]) == 2
    assert main(["--unity-bridge", "--demo", "--relax-missing", "--seconds", ".01"]) == 2
    existing = tmp_path / "existing.json"
    existing.write_text("preserve")
    assert main(["--unity-bridge", "--demo", "--unity-rig", str(existing)]) == 2
    assert existing.read_text() == "preserve"


def test_actual_cli_loopback_is_synthetic_and_ignores_environment_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("TRICKROOM_CAMERA_URL", "http://example.invalid/never-open")
    monkeypatch.setenv("TRICKROOM_AVATAR", "missing-private-avatar.glb")
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    report, rig = tmp_path / "report.json", tmp_path / "rig.json"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "trickroom",
            "--unity-bridge",
            "--demo",
            "--unity-port",
            str(port),
            "--seconds",
            "1.5",
            "--report",
            str(report),
            "--unity-rig",
            str(rig),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert "TRP1 ready" in process.stdout.readline()
        gate = SequenceGate()
        with socket.create_connection(("127.0.0.1", port), timeout=1) as peer:
            for request in range(1, 4):
                sent = time.perf_counter()
                peer.sendall(REQUEST.pack(b"TRQ1", request))
                size = LENGTH.unpack(receive_exact(peer, 4, sent + 0.2))[0]
                p = decode(receive_exact(peer, size, sent + 0.2))
                gate.accept(p, request, time.perf_counter() - sent)
                assert p.source_kind == 1 and any(p.valid)
        stdout, stderr = process.communicate(timeout=5)
        assert process.returncode == 0, (stdout, stderr)
        data = json.loads(report.read_text())
        assert data["packets"] == 3 and data["shutdown_complete"]
        assert not data["pose_samples_saved"] and not data["raw_pixels_saved"]
        assert not data["sensor_latency_measured"]
        assert json.loads(rig.read_text()) == RigBinding(AvatarInstance(sample_asset())).document
    finally:
        if process.poll() is None:
            process.terminate()
            process.communicate(timeout=5)


def bridge_input(*, key=("demo", 1), kind=1, state=None, face=None):
    now = time.perf_counter()
    return BridgeInput(
        key,
        kind,
        state if state is not None else demo_observation(1, now),
        MotionOptions(enabled=True, interpolation_delay=0),
        face or FaceResponse().settings(),
    )


@pytest.fixture
def gui_bridge():
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    bridge = StudioBridge(port)
    try:
        yield bridge
    finally:
        bridge.close()
        bridge.join(1.5)
        assert not bridge.alive


def pull(peer, request):
    now = time.perf_counter()
    peer.sendall(REQUEST.pack(b"TRQ1", request))
    size = LENGTH.unpack(receive_exact(peer, 4, now + 0.5))[0]
    return decode(receive_exact(peer, size, now + 0.5))


def test_gui_bridge_uses_observations_only_and_clears_face_partial_and_stale(
    gui_bridge, monkeypatch
):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("GUI output must not open capture, infer again or CPU-deform.")

    monkeypatch.setattr(Camera, "start", forbidden)
    monkeypatch.setattr("trickroom.assets.retarget.deform", forbidden)
    gui_bridge.publish(bridge_input())
    with socket.create_connection(("127.0.0.1", gui_bridge.port), timeout=1) as peer:
        first = pull(peer, 1)
        assert all(first.valid) and first.face_valid
        state = replace(demo_observation(1.1, time.perf_counter(), cropped=True), face=None)
        gui_bridge.publish(bridge_input(state=state))
        partial = pull(peer, 2)
        roles = RigBinding(AvatarInstance(sample_asset())).roles
        assert partial.valid[roles.index("hand_left")]
        assert not partial.valid[roles.index("foot_left")]
        assert not partial.face_valid and not any(partial.morphs)
        gui_bridge.publish(bridge_input(state=demo_observation(1.2, time.perf_counter() - 1)))
        stale = pull(peer, 3)
        assert not any(stale.valid) and not stale.face_valid
        assert stale.sequence > partial.sequence > first.sequence
    assert not gui_bridge.status.error


def test_gui_source_switch_reconnects_with_new_session_and_seek_preserves_face_settings(gui_bridge):
    response = FaceResponse()
    response.enabled = response.calibrated = True
    response.neutral[2] = 0.25
    response.set_gain("jaw_open", 2)
    settings = response.settings()
    gui_bridge.publish(bridge_input(face=settings))
    with socket.create_connection(("127.0.0.1", gui_bridge.port), timeout=1) as old:
        first = pull(old, 1)
        source = replace(demo_observation(0, time.perf_counter()), media_time=0, generation=1)
        gui_bridge.publish(bridge_input(key=("input", 2), kind=2, state=source, face=settings))
        old.sendall(REQUEST.pack(b"TRQ1", 2))
        assert old.recv(1) == b""
    with socket.create_connection(("127.0.0.1", gui_bridge.port), timeout=1) as new:
        replay = pull(new, 3)
        assert replay.session != first.session and replay.source_kind == 2
        assert replay.generation == 1 and replay.source_time == 0
        channel = list(sample_asset().primitives[0].target_names).index("TR_Jaw_Open")
        shaped = response.apply(source, source.completed_at)
        assert replay.morphs[channel] == pytest.approx(shaped.face.expression.jaw_open)
        seek = replace(
            source, generation=2, sequence=0, media_time=0, captured_at=time.perf_counter()
        )
        seek = replace(seek, completed_at=seek.captured_at)
        gui_bridge.publish(bridge_input(key=("input", 2), kind=2, state=seek, face=settings))
        after = pull(new, 4)
        assert after.session == replay.session and after.generation == 2
        assert after.morphs[channel] == pytest.approx(replay.morphs[channel])


@pytest.mark.parametrize("prefix", [b"bad request!", b"TRQ1"])
def test_gui_bridge_bad_or_partial_peer_does_not_crash_and_shutdown_is_bounded(gui_bridge, prefix):
    gui_bridge.publish(bridge_input())
    with socket.create_connection(("127.0.0.1", gui_bridge.port), timeout=1) as peer:
        peer.sendall(prefix)
        started = time.perf_counter()
        gui_bridge.close()
        gui_bridge.join(1)
        assert not gui_bridge.alive and time.perf_counter() - started < 1
        assert not gui_bridge.status.error


def test_gui_bridge_producer_failure_is_visible_not_a_peer_disconnect(gui_bridge, caplog):
    bad = replace(demo_observation(1, time.perf_counter()), completed_at=float("nan"))
    gui_bridge.publish(bridge_input(state=bad))
    with socket.create_connection(("127.0.0.1", gui_bridge.port), timeout=1) as peer:
        peer.sendall(REQUEST.pack(b"TRQ1", 1))
        assert peer.recv(1) == b""
    gui_bridge.join(1)
    assert not gui_bridge.alive and gui_bridge.status.connection == "ERROR"
    assert "ValueError" in gui_bridge.status.error
    assert "Unity output worker failed" in caplog.text


def test_gui_bridge_conflicting_port_fails_without_stopping_existing_output(gui_bridge):
    with pytest.raises(OSError):
        StudioBridge(gui_bridge.port)
    assert gui_bridge.alive
    with pytest.raises(ValueError, match="strict"):
        gui_bridge.publish(replace(bridge_input(), motion=MotionOptions(relax_missing=True)))


def test_face_settings_copy_is_session_only_and_independent():
    original, copy = FaceResponse(), FaceResponse()
    original.calibrated = original.enabled = True
    original.neutral[2] = 0.2
    original.set_gain("jaw_open", 2)
    settings = original.settings()
    copy.configure(settings)
    state = demo_observation(1, 11)
    assert copy.apply(state, 11) == original.apply(state, 11)
    copy.neutral[2] = 0.7
    assert original.neutral[2] == settings.neutral[2] == 0.2
    with pytest.raises(ValueError, match="settings"):
        copy.configure(replace(settings, gains=(float("nan"),) * len(CHANNELS)))


class GuiVariable:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


@pytest.fixture
def bridge_gui():
    app = Studio.__new__(Studio)
    app._unity_bridge = None
    app._unity_stopping = False
    app._demo_start = 10
    app.demo, app.runtime, app._disconnecting = True, None, False
    app.unity_port, app.unity_info = GuiVariable("39570"), GuiVariable("")
    app.unity_button, app.unity_port_entry = Mock(), Mock()
    app.rig_motion, app.rig_constraints = GuiVariable(True), GuiVariable(True)
    app.rig_space, app.face_shaping = GuiVariable("world"), GuiVariable(True)
    app.crop_demo = GuiVariable(False)
    app.face_gains = {name: GuiVariable(1) for name in CHANNELS}
    app.render_worker = SimpleNamespace(status=GraphicsStatus())
    return app


def test_gui_unity_start_failure_is_actionable_and_does_not_start_capture(bridge_gui, monkeypatch):
    def busy(*_args):
        raise OSError("fixture port occupied")

    monkeypatch.setattr("trickroom.studio.StudioBridge", busy)
    bridge_gui.toggle_unity()
    assert bridge_gui._unity_bridge is None and bridge_gui.runtime is None
    assert "stop the CLI" in bridge_gui.unity_info.get()
    bridge_gui.unity_port.set("wrong")
    bridge_gui.toggle_unity()
    assert "1 to 65535" in bridge_gui.unity_info.get()


@pytest.mark.parametrize("mode", ["demo", "live", "paused", "ended", "disconnecting"])
def test_gui_unity_routing_and_loss_never_refresh_a_paused_sample(bridge_gui, mode):
    app = bridge_gui
    app.demo = mode == "demo"
    observation = demo_observation(1, 11)
    if mode != "demo":
        app.runtime = SimpleNamespace(
            observation=observation,
            status=SimpleNamespace(
                state={"paused": "PAUSED", "ended": "ENDED"}.get(mode, "RUNNING")
            ),
            camera=SimpleNamespace(source=Source("file" if mode == "paused" else "device", 0)),
        )
    app._disconnecting = mode == "disconnecting"
    bridge = Mock(alive=True, port=39570)
    bridge.status = BridgeStatus(
        valid_nodes=21, face_valid=True, kind=1 if app.demo else 3, sent_at=11
    )
    app._unity_bridge = bridge
    app._update_unity(11)
    item = bridge.publish.call_args.args[0]
    assert item.kind == (1 if app.demo else 2 if mode == "paused" else 3)
    assert not item.motion.relax_missing and item.motion.interpolation_delay == 0
    assert (
        item.observation is None
        if mode in ("paused", "ended", "disconnecting")
        else item.observation is not None
    )
    if item.observation is None:
        assert "Last sent rig 0/21" in app.unity_info.get()


def test_gui_demo_restart_changes_transport_incarnation_and_stop_keeps_capture(bridge_gui):
    app = bridge_gui
    bridge = Mock(alive=True, port=39570, status=BridgeStatus())
    app._unity_bridge = bridge
    app._update_unity(11)
    before = bridge.publish.call_args.args[0].source_key
    app._demo_start = 12
    app._update_unity(12.1)
    assert bridge.publish.call_args.args[0].source_key != before
    runtime = app.runtime = Mock()
    app.toggle_unity()
    bridge.close.assert_called_once()
    runtime.stop.assert_not_called()
    bridge.alive = False
    app._update_unity(12.2)
    assert app._unity_bridge is None
    app.unity_port_entry.configure.assert_called_with(state="normal")


def test_tracking_debug_shortcut_never_enables_raw_camera(bridge_gui):
    app = bridge_gui
    app.debug_options = {name: GuiVariable(False) for name in ("input", "skeleton", "face")}
    app.toggle_debug = Mock()
    app.open_tracking_debug()
    assert not app.debug_options["input"].get()
    assert app.debug_options["skeleton"].get() and app.debug_options["face"].get()
    assert [call.args[0] for call in app.toggle_debug.call_args_list] == ["skeleton", "face"]


def test_slow_graphics_reset_cannot_carry_old_face_calibration_into_new_source(bridge_gui):
    app = bridge_gui
    response = FaceResponse()
    response.calibrated = response.enabled = True
    response.neutral[2] = 0.4
    app.render_worker.status = GraphicsStatus(face_settings=response.settings())
    app._unity_bridge = Mock(alive=True, port=39570, status=BridgeStatus())
    app._unity_face_barrier = Future()
    app._update_unity(11)
    settings = app._unity_bridge.publish.call_args.args[0].face
    assert not settings.calibrated and settings.neutral[2] == 0
    # GraphicsWorker publishes status before completing its command future.
    response.reset()
    app.render_worker.status = GraphicsStatus(face_settings=response.settings())
    app._unity_face_barrier.set_result(None)
    app._update_unity(11.1)
    assert not app._unity_bridge.publish.call_args.args[0].face.calibrated
