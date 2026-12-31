"""Exact model/rest binding and X-reflected parent-local rotations, in metres."""

from __future__ import annotations

import hashlib
import json

import numpy as np

from trickroom.assets.animation import global_transforms
from trickroom.assets.math3d import decompose, matrix_quaternion, quaternion_matrix
from trickroom.assets.profile import PARENTS, SHAPES, RigProfile
from trickroom.assets.retarget import AvatarInstance
from trickroom.assets.types import Asset, Node, Primitive
from trickroom.bridge.protocol import MAX_MORPHS, MAX_NODES


def unity_quaternion(q):
    return (float(q[0]), float(-q[1]), float(-q[2]), float(q[3]))


def sample_asset() -> Asset:
    """Original technical mannequin, not the procedural Studio character or user artwork."""
    positions = {
        "hips": (0, 1, 0),
        "spine": (0, 0.15, 0),
        "chest": (0, 0.2, 0),
        "neck": (0, 0.2, 0),
        "head": (0, 0.13, 0),
        "upper_arm_left": (0.22, 0.1, 0),
        "lower_arm_left": (0.28, 0, 0),
        "hand_left": (0.25, 0, 0),
        "upper_arm_right": (-0.22, 0.1, 0),
        "lower_arm_right": (-0.28, 0, 0),
        "hand_right": (-0.25, 0, 0),
        "upper_leg_left": (0.1, 0, 0),
        "lower_leg_left": (0, -0.45, 0.02),
        "foot_left": (0, -0.45, -0.02),
        "upper_leg_right": (-0.1, 0, 0),
        "lower_leg_right": (0, -0.45, 0.02),
        "foot_right": (0, -0.45, -0.02),
        "toes_left": (0, -0.04, 0.15),
        "toes_right": (0, -0.04, 0.15),
        "eye_left": (0.045, 0.06, 0.09),
        "eye_right": (-0.045, 0.06, 0.09),
    }
    bones = {name: i for i, name in enumerate(positions)}
    nodes = tuple(
        Node(
            name,
            bones[PARENTS[name]] if name in PARENTS else -1,
            np.array(position),
            np.array((0.0, 0, 0, 1)),
            np.ones(3),
        )
        for name, position in positions.items()
    )
    return control_rig("Unity technical mannequin", "", nodes, tuple(bones))


def control_rig(name: str, digest: str, nodes: tuple[Node, ...], roles: tuple[str, ...]) -> Asset:
    """A parent-first pose target with one logical face and no renderable geometry."""
    bones = {role: index for index, role in enumerate(roles)}
    empty = np.empty((0, 3))
    face = Primitive(
        bones["head"],
        empty,
        None,
        np.empty((0, 2)),
        np.empty((0, 4)),
        np.empty((0, 3), dtype=int),
        0,
        None,
        None,
        np.empty((len(SHAPES), 0, 3)),
        np.empty((len(SHAPES), 0, 3)),
        tuple(SHAPES.values()),
        np.zeros(len(SHAPES)),
    )
    asset = Asset(
        name,
        digest,
        nodes,
        tuple(range(len(nodes))),
        np.empty((0, 4, 4)),
        (),
        (),
        (),
        (face,),
        (),
        RigProfile(),
        bones,
        roles,
    )
    asset.rest_globals = global_transforms(asset, {})
    return asset


class RigBinding:
    def __init__(self, instance: AvatarInstance) -> None:
        self.instance = instance
        asset = instance.asset
        self.order = asset.order
        if not 1 <= len(self.order) <= MAX_NODES:
            raise ValueError("Unity bridge supports 1..256 nodes.")
        remap = {source: i for i, source in enumerate(self.order)}
        self.parents = [
            remap[asset.nodes[i].parent] if asset.nodes[i].parent >= 0 else -1 for i in self.order
        ]
        self.roles = [asset.driver_for_node[i] or "" for i in self.order]
        nodes = []
        for i, parent, role in zip(self.order, self.parents, self.roles, strict=True):
            node = asset.nodes[i]
            if not np.allclose(node.scale, node.scale[0], atol=1e-6) or node.scale[0] <= 0:
                raise ValueError("Unity bridge requires positive uniform node scales.")
            if not -1 <= parent < len(nodes):
                raise ValueError("Unity bridge requires parent-before-child hierarchy.")
            nodes.append(
                {
                    "name": node.name,
                    "parent": parent,
                    "role": role,
                    "position": [-float(node.translation[0]), *map(float, node.translation[1:])],
                    "rotation": list(unity_quaternion(node.rotation)),
                    "scale": list(map(float, node.scale)),
                }
            )
        self.channels = []
        for primitive in asset.primitives:
            for index, name in enumerate(primitive.target_names):
                channel = (primitive.node, index, name)
                if any(c[0] == channel[0] and c[2] == name for c in self.channels):
                    raise ValueError("Unity bridge needs unique morph names per source node.")
                self.channels.append(channel)
        if len(self.channels) > MAX_MORPHS:
            raise ValueError("Unity bridge supports at most 256 morph controls.")
        body = {
            "schemaVersion": 1,
            "coordinates": "unity-x-reflected-local-metres",
            "nodes": nodes,
            "morphs": [{"node": remap[n], "name": name} for n, _, name in self.channels],
        }
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
        self.digest = hashlib.sha256(canonical.encode()).digest()
        self.manifest = {"rig": self.digest.hex(), **body}
        self.document = {"rig": self.digest.hex(), "definition": canonical}

    def pose(self, evaluation, face_valid: bool):
        asset = self.instance.asset
        quaternions, valid = [], []
        source_rotations, presented_rotations = {}, {}
        rebased = {}
        for index, role in zip(self.order, self.roles, strict=True):
            source_parent = asset.nodes[index].parent
            local = evaluation.globals[index]
            if source_parent >= 0:
                local = np.linalg.solve(evaluation.globals[source_parent], local)
            translation, rotation, scale = decompose(local)
            if not (
                np.allclose(translation, asset.nodes[index].translation, atol=1e-5)
                and np.allclose(scale, asset.nodes[index].scale, atol=1e-5)
            ):
                raise ValueError("Unity bridge live pose must retain authored translations/scales.")
            available = role in evaluation.active if role else True
            if role in ("eye_left", "eye_right") and not face_valid:
                available = False
            original_parent = source_rotations[source_parent] if source_parent >= 0 else np.eye(3)
            presented_parent = (
                presented_rotations[source_parent] if source_parent >= 0 else np.eye(3)
            )
            source_rotations[index] = original_parent @ quaternion_matrix(rotation)
            # Invisible rest anchors must not change an independently tracked child's orientation.
            parent_rebased = source_parent >= 0 and rebased[source_parent]
            if not available:
                rotation = asset.nodes[index].rotation
            elif parent_rebased:
                rotation = matrix_quaternion(presented_parent.T @ source_rotations[index])
            rebased[index] = parent_rebased or not available
            presented_rotations[index] = presented_parent @ quaternion_matrix(rotation)
            valid.append(int(available))
            quaternions.append(unity_quaternion(rotation))
        morphs = tuple(
            float(np.clip(evaluation.morphs[n][i], 0, 1)) if face_valid else 0.0
            for n, i, _ in self.channels
        )
        return tuple(quaternions), tuple(valid), morphs
