"""Validate and align an explicitly selected external Starfield skeleton."""

from __future__ import annotations

import numpy as np

from ...format.generated.blocks import BSSkinBoneData, BSSkinInstance
from ...format.versions import GameProfile, detect_profile
from ..armature_in import (
    ArmatureData,
    BoneData,
    is_armature_node,
    ninode_tree_to_armature_data,
    node_local_matrix,
)
from .starfield import STARFIELD_METRIC_TO_NIF, resolve_bsgeometry_bone_palette

BIND_ALIGNMENT_TOLERANCE = 5e-5


class StarfieldSkeletonError(ValueError):
    """The selected skeleton cannot represent this mesh's skin binds."""


def _block(table, reference, expected):
    if not isinstance(reference, int) or not 0 <= reference < len(table.blocks):
        raise StarfieldSkeletonError("Missing Starfield skin or bone-data reference")
    block = table.blocks[reference]
    if not isinstance(block, expected):
        raise StarfieldSkeletonError(f"Expected {expected.__name__} at block {reference}")
    return block


def _rigid_matrix(block):
    if (
        block.rotation is None
        or block.translation is None
        or not np.isclose(block.scale, 1.0, atol=1e-5, rtol=0)
    ):
        raise StarfieldSkeletonError("External skeleton rest transforms must have unit scale")
    matrix = node_local_matrix(block).astype(np.float64)
    basis = matrix[:3, :3]
    if (
        not np.isfinite(matrix).all()
        or not np.allclose(basis.T @ basis, np.eye(3), atol=5e-5, rtol=0)
        or not np.isclose(np.linalg.det(basis), 1.0, atol=5e-5, rtol=0)
    ):
        raise StarfieldSkeletonError(
            "External skeleton contains a non-rigid or non-finite transform"
        )
    return matrix


def _validate_tree(table):
    context = table.ctx
    if (
        detect_profile(context.version, context.user_version, context.bs_version)
        != GameProfile.STARFIELD
    ):
        raise StarfieldSkeletonError("Select a Starfield skeleton NIF")
    roots = list(table.footer.roots)
    if len(roots) != 1:
        raise StarfieldSkeletonError("External skeleton must have exactly one root")
    pending = [(roots[0], 0)]
    visited = set()
    while pending:
        reference, depth = pending.pop()
        if reference in visited or depth > 256:
            raise StarfieldSkeletonError("Cyclic, shared or excessively deep skeleton hierarchy")
        if not isinstance(reference, int) or not 0 <= reference < len(table.blocks):
            raise StarfieldSkeletonError("Invalid skeleton child reference")
        block = table.blocks[reference]
        if not is_armature_node(block):
            if depth == 0:
                raise StarfieldSkeletonError("External skeleton root is not a bone node")
            continue
        visited.add(reference)
        _rigid_matrix(block)
        pending.extend(
            (child, depth + 1) for child in block.children if child not in (-1, 0xFFFFFFFF)
        )
    return roots[0]


def starfield_skeleton_to_armature_data(shape, table, skeleton_table) -> ArmatureData:
    """Align metric skeleton globals using every palette-aligned skin-to-bone bind.

    Bone-global times skin-to-bone must be one common rigid transform, within
    5e-5 absolute matrix units (translations are metric). Only unit-scale rest
    hierarchies are supported. Returned bone translations use the external
    mesh bridge's NIF-unit convention; source tables are never mutated.
    """
    root = _validate_tree(skeleton_table)
    source = ninode_tree_to_armature_data(skeleton_table, root)
    for bone in source.bones:
        if not bone.name:
            bone.name = f"Bone.{bone.source_block_index}"
    bones = {bone.name: bone for bone in source.bones}
    if len(bones) != len(source.bones):
        raise StarfieldSkeletonError("External skeleton bone names must be unique and nonempty")
    skin = _block(table, shape.skin, BSSkinInstance)
    binds = _block(table, skin.data, BSSkinBoneData)
    palette = resolve_bsgeometry_bone_palette(shape, table)
    if not palette or any(not name for name in palette) or len(set(palette)) != len(palette):
        raise StarfieldSkeletonError("Starfield skin palette must be nonempty and unique")
    if (
        skin.num_bones != len(palette)
        or len(skin.bones) != len(palette)
        or (binds.num_bones != len(palette) or len(binds.bone_list) != len(palette))
    ):
        raise StarfieldSkeletonError("Starfield skin palette and bind counts differ")
    missing = set(palette) - bones.keys()
    if missing:
        raise StarfieldSkeletonError(
            f"Skeleton is missing skin bones: {', '.join(sorted(missing))}"
        )
    products = np.asarray(
        [
            bones[name].world_matrix.astype(np.float64) @ _rigid_matrix(bind)
            for name, bind in zip(palette, binds.bone_list, strict=True)
        ]
    )
    if not np.allclose(products, products[0], atol=BIND_ALIGNMENT_TOLERANCE, rtol=0):
        raise StarfieldSkeletonError("Skeleton and mesh skin binds do not share one alignment")
    alignment = np.linalg.inv(products[0])
    worlds = []
    for bone in source.bones:
        world = alignment @ bone.world_matrix.astype(np.float64)
        world[:3, 3] *= float(np.float32(STARFIELD_METRIC_TO_NIF))
        worlds.append(world)
    result = ArmatureData(name=source.name)
    for bone, world in zip(source.bones, worlds, strict=True):
        local = np.linalg.solve(worlds[bone.parent], world) if bone.parent >= 0 else world
        result.bones.append(
            BoneData(
                name=bone.name,
                parent=bone.parent,
                local_matrix=local.astype(np.float32),
                world_matrix=world.astype(np.float32),
                source_block_index=bone.source_block_index,
            )
        )
    return result
