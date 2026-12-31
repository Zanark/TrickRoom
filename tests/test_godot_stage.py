from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest
from glb_helpers import FIXTURE, changed_glb

from tools import start_godot
from trickroom.assets.gltf import load_asset
from trickroom.assets.math3d import quaternion_matrix
from trickroom.assets.retarget import AvatarInstance
from trickroom.bridge.godot import load_stage_rig
from trickroom.bridge.producer import PoseProducer
from trickroom.bridge.rig import unity_quaternion
from trickroom.demo import demo_observation


def test_control_only_rig_gives_the_authored_rotations_and_named_morphs(monkeypatch):
    reference = AvatarInstance(load_asset(FIXTURE))
    monkeypatch.setattr("trickroom.assets.gltf._textures", Mock(side_effect=AssertionError))
    monkeypatch.setattr("trickroom.assets.retarget.deform", Mock(side_effect=AssertionError))
    rig = load_stage_rig(FIXTURE)
    producer = PoseProducer(AvatarInstance(rig), started=1.0)
    reference.configure_motion(producer.options)
    state = demo_observation(1.25, 2.25)
    target = reference.evaluate_pose(state, 2.25)
    pose = producer.snapshot(state, 2.25, 42)
    assert not rig.textures and not rig.skins and all(pose.valid)
    world = []
    for node, role, quaternion in zip(
        rig.nodes, producer.binding.roles, pose.rotations, strict=True
    ):
        local = quaternion_matrix(unity_quaternion(quaternion)) @ np.diag(node.scale)
        world.append(local if node.parent < 0 else world[node.parent] @ local)
        np.testing.assert_allclose(
            world[-1], target.globals[reference.asset.bones[role], :3, :3], atol=1e-6
        )
    face = reference.asset.primitives[0]
    expected = dict(zip(face.target_names, target.morphs[face.node], strict=True))
    assert dict(zip(rig.primitives[0].target_names, pose.morphs, strict=True)) == expected


def test_face_only_survives_cropping_but_never_survives_source_expiry():
    rig = load_stage_rig(FIXTURE)
    producer = PoseProducer(AvatarInstance(rig), started=5)
    state = replace(demo_observation(1, 6), joints=(), world_joints=())
    pose = producer.snapshot(state, 6, 1)
    assert pose.valid[rig.bones["head"]] and any(pose.morphs)
    assert not pose.valid[rig.bones["hips"]] and not pose.valid[rig.bones["upper_arm_left"]]
    expired = producer.snapshot(state, 6.61, 2)
    assert not any(expired.valid) and not any(expired.morphs)


@pytest.mark.parametrize(
    ("mutate", "reason"),
    [
        (lambda d: d["images"][0].update(uri="outside.png"), "Embed"),
        (lambda d: d.update(cameras=[{}]), "cameras"),
        (lambda d: d["nodes"][-1].update(translation=[0, 1, 0]), "identity"),
        (lambda d: d["meshes"][0]["extras"]["targetNames"].__setitem__(1, "Other"), "twelve"),
        (lambda d: d["accessors"][0].update(count=8_000_000), "accessor.count"),
    ],
)
def test_unfit_stage_file_is_rejected_before_launch(tmp_path, mutate, reason):
    with pytest.raises(ValueError, match=reason):
        load_stage_rig(changed_glb(tmp_path, mutate))


def test_editor_may_have_unsaved_work_when_studio_closes(monkeypatch):
    root, studio, editor = Mock(), Mock(), Mock()
    studio._closing = False
    studio.exit_code = 0
    editor.poll.return_value = None
    root.mainloop.side_effect = lambda: setattr(studio, "_closing", True)
    launch = Mock(return_value=editor)
    job = Mock(side_effect=AssertionError("An editor must not enter the player kill job"))
    monkeypatch.setattr(start_godot.sys, "argv", ["start_godot.py", "--editor"])
    monkeypatch.setattr(start_godot.tk, "Tk", lambda: root)
    monkeypatch.setattr(start_godot, "Studio", Mock(return_value=studio))
    monkeypatch.setattr(start_godot, "load_defaults", Mock())
    monkeypatch.setattr(start_godot, "launch_stage", launch)
    monkeypatch.setattr(start_godot, "WorkerJob", job)
    assert start_godot.main() == 0
    launch.assert_called_once_with(studio, FIXTURE, editor=True)
    editor.terminate.assert_not_called()
    editor.wait.assert_not_called()


def test_studio_close_requests_recorder_finalization_before_closing_the_game_job(monkeypatch):
    root, studio, game, job = Mock(), Mock(), Mock(), Mock()
    studio._closing = False
    studio.exit_code = 0
    game._handle = 123
    game.poll.return_value = None
    root.mainloop.side_effect = lambda: setattr(studio, "_closing", True)
    launch = Mock(return_value=game)

    def finish(timeout):
        assert timeout == 3 and launch.call_args.kwargs["close_request"].is_file()
        job.close.assert_not_called()
        game.poll.return_value = 0

    game.wait.side_effect = finish
    monkeypatch.setattr(start_godot.sys, "argv", ["start_godot.py"])
    monkeypatch.setattr(start_godot.tk, "Tk", lambda: root)
    monkeypatch.setattr(start_godot, "Studio", Mock(return_value=studio))
    monkeypatch.setattr(start_godot, "load_defaults", Mock())
    monkeypatch.setattr(start_godot, "launch_stage", launch)
    monkeypatch.setattr(start_godot, "WorkerJob", lambda _: job)
    assert start_godot.main() == 0
    game.wait.assert_called_once()
    game.terminate.assert_not_called()
    job.close.assert_called_once()
    assert not launch.call_args.kwargs["close_request"].exists()
