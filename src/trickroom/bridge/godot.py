"""Prepare a pose-only rig for the Godot stage. Godot owns the original GLB's visual data."""

from __future__ import annotations

import io
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image

from trickroom.assets.gltf import Accessors, integer, read_glb, read_skeleton, table
from trickroom.assets.profile import LIMITS, SHAPES, RigProfile
from trickroom.assets.types import Asset
from trickroom.bridge.rig import control_rig


def _check_stage_resources(document, binary) -> None:
    if (
        document.get("extensionsUsed")
        or document.get("extensionsRequired")
        or document.get("cameras")
    ):
        raise ValueError("Use a standalone character without glTF extensions or cameras.")
    reader = Accessors(document, binary, buffer_limit=LIMITS["file_bytes"])
    samples = sum(integer(a.get("count"), "accessor.count", 1, 2_000_000) for a in reader.accessors)
    if samples > 6_000_000:
        raise ValueError("The character exceeds the Godot prototype's accessor budget.")
    pixels = 0
    for image in table(document, "images", LIMITS["textures"]):
        if "uri" in image or image.get("mimeType") not in ("image/png", "image/jpeg"):
            raise ValueError("Embed all PNG/JPEG images in the GLB.")
        with Image.open(
            io.BytesIO(reader.view_bytes(image.get("bufferView"))), formats=("PNG", "JPEG")
        ) as header:
            pixels += header.width * header.height
            if max(header.size) > LIMITS["image_dimension"] or pixels > 32 * 1024 * 1024:
                raise ValueError("Godot stage images exceed 4096 per side or 32M total pixels.")
    names = set()
    for mesh in table(document, "meshes", LIMITS["primitives"]):
        targets = mesh.get("extras", {}).get("targetNames", [])
        if not isinstance(targets, list) or len(set(targets)) != len(targets):
            raise ValueError("Use unique named blend shapes per mesh.")
        names.update(targets)
        for surface in table(mesh, "primitives", LIMITS["primitives"]):
            attrs = surface["attributes"]
            if (
                surface.get("mode", 4) != 4
                or not {"JOINTS_0", "WEIGHTS_0"} <= attrs.keys()
                or "JOINTS_1" in attrs
                or len(surface.get("targets", [])) != len(targets)
            ):
                raise ValueError(
                    "Expected skinned triangles with four influences and named shapes."
                )
    if names != set(SHAPES.values()):
        raise ValueError("The Godot prototype needs the twelve standard TR_ facial shapes.")


def load_stage_rig(path: Path) -> Asset:
    """For trusted local exports only; this is not Python renderer validation."""
    try:
        document, binary, digest = read_glb(path, buffer_limit=LIMITS["file_bytes"])
        _check_stage_resources(document, binary)
        nodes, order, rest, bones = read_skeleton(document, RigProfile())
        roles = {index: role for role, index in bones.items()}
        indices = [i for i in order if i in roles]
        remap = {i: j for j, i in enumerate(indices)}
        controls = []
        for i in indices:
            node = nodes[i]
            parent = remap.get(node.parent, -1)
            if parent < 0 and (
                i != bones["hips"]
                or (node.parent >= 0 and not np.allclose(rest[node.parent], np.eye(4)))
            ):
                raise ValueError("Use direct humanoid bone parents and an identity armature root.")
            controls.append(replace(node, parent=parent, mesh=None, skin=None, weights=None))
        return control_rig(
            "Godot character", digest, tuple(controls), tuple(roles[i] for i in indices)
        )
    except (
        AttributeError,
        IndexError,
        KeyError,
        OSError,
        TypeError,
        Image.DecompressionBombError,
    ) as error:
        raise ValueError("Cannot read the selected character's GLB metadata.") from error
