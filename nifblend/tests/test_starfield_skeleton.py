"""External Starfield skeleton alignment and rejection contracts."""

from types import SimpleNamespace

import numpy as np
import pytest

from nifblend.bridge.games.starfield_skeleton import (
    StarfieldSkeletonError,
    starfield_skeleton_to_armature_data,
)
from nifblend.format.generated.blocks import (
    BSGeometry,
    BSSkinBoneData,
    BSSkinInstance,
    NiNode,
    SkinAttach,
)
from nifblend.format.generated.structs import BSSkinBoneTrans, Matrix33, Vector3, string


def _text(value):
    return SimpleNamespace(value=list(value.encode()))


def _rotation():
    return Matrix33(m11=1, m22=1, m33=1)


@pytest.fixture
def skeleton_case():
    nodes = [
        NiNode(
            name=string(index=0),
            rotation=Matrix33(m12=-1, m21=1, m33=1),
            translation=Vector3(3, 4, 5),
            scale=1,
            num_children=1,
            children=[1],
        ),
        NiNode(
            name=string(index=1),
            rotation=_rotation(),
            translation=Vector3(),
            scale=1,
            num_children=1,
            children=[2],
        ),
        NiNode(name=string(index=2), rotation=_rotation(), translation=Vector3(0, 0, 2), scale=1),
    ]
    skeleton = SimpleNamespace(
        blocks=nodes,
        footer=SimpleNamespace(roots=[0]),
        header=SimpleNamespace(strings=[_text(name) for name in ("Export", "Root", "Chest")]),
        ctx=SimpleNamespace(version=0x14020007, user_version=12, bs_version=172),
    )
    shape = BSGeometry(skin=1, num_extra_data_list=1, extra_data_list=[3])
    skin = BSSkinInstance(data=2, num_bones=2, bones=[-1, -1])
    binds = BSSkinBoneData(
        num_bones=2,
        bone_list=[
            BSSkinBoneTrans(rotation=_rotation(), translation=Vector3(), scale=1),
            BSSkinBoneTrans(rotation=_rotation(), translation=Vector3(0, 0, -2), scale=1),
        ],
    )
    table = SimpleNamespace(
        blocks=[shape, skin, binds, SkinAttach(bones=[_text("Root"), _text("Chest")])]
    )
    return shape, table, skeleton


def test_starfield_skeleton_aligns_metric_binds_without_mutation(skeleton_case):
    shape, table, skeleton = skeleton_case
    result = starfield_skeleton_to_armature_data(shape, table, skeleton)
    assert [bone.name for bone in result.bones] == ["Export", "Root", "Chest"]
    assert [bone.parent for bone in result.bones] == [-1, 0, 1]
    np.testing.assert_allclose(result.bones[0].world_matrix, np.eye(4), atol=1e-6)
    np.testing.assert_allclose(result.bones[1].world_matrix, np.eye(4), atol=1e-6)
    np.testing.assert_allclose(result.bones[2].world_matrix[:3, 3], [0, 0, 139.938], atol=1e-5)
    np.testing.assert_array_equal(result.bones[2].local_matrix, result.bones[2].world_matrix)
    assert skeleton.blocks[0].translation == Vector3(3, 4, 5)
    assert table.blocks[2].bone_list[1].translation.z == -2


def test_starfield_skeleton_names_unweighted_structural_node(skeleton_case):
    shape, table, skeleton = skeleton_case
    skeleton.header.strings[0] = _text("")
    result = starfield_skeleton_to_armature_data(shape, table, skeleton)
    assert result.bones[0].name == "Bone.0"
    assert result.bones[1].parent == 0


@pytest.mark.parametrize(
    "defect",
    [
        "missing_bone",
        "duplicate_name",
        "cycle",
        "shared_child",
        "invalid_child",
        "multiple_roots",
        "scaled_bone",
        "nonfinite",
        "conflicting_bind",
        "missing_skin",
        "wrong_data",
        "count_mismatch",
        "duplicate_palette",
        "wrong_profile",
        "zero_scale",
        "bad_rotation",
        "empty_palette_name",
    ],
)
def test_starfield_skeleton_rejects_incompatible_inputs(skeleton_case, defect):
    shape, table, skeleton = skeleton_case
    if defect == "missing_bone":
        skeleton.header.strings[2] = _text("Other")
    elif defect == "duplicate_name":
        skeleton.blocks[2].name.index = 1
    elif defect == "cycle":
        skeleton.blocks[2].children = [0]
    elif defect == "shared_child":
        skeleton.blocks[0].children.append(2)
    elif defect == "invalid_child":
        skeleton.blocks[0].children = [100]
    elif defect == "multiple_roots":
        skeleton.footer.roots.append(1)
    elif defect == "scaled_bone":
        skeleton.blocks[2].scale = 2
    elif defect == "nonfinite":
        skeleton.blocks[2].translation.x = float("nan")
    elif defect == "conflicting_bind":
        table.blocks[2].bone_list[1].translation.x = 0.1
    elif defect == "missing_skin":
        shape.skin = -1
    elif defect == "wrong_data":
        table.blocks[1].data = 3
    elif defect == "count_mismatch":
        table.blocks[2].num_bones = 1
    elif defect == "duplicate_palette":
        table.blocks[3].bones[1] = _text("Root")
    elif defect == "wrong_profile":
        skeleton.ctx.bs_version = 100
    elif defect == "zero_scale":
        skeleton.blocks[2].scale = 0
    elif defect == "bad_rotation":
        skeleton.blocks[2].rotation.m12 = 0.5
    elif defect == "empty_palette_name":
        table.blocks[3].bones[1] = _text("")
    with pytest.raises(StarfieldSkeletonError):
        starfield_skeleton_to_armature_data(shape, table, skeleton)
