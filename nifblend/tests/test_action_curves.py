"""Slot selection and curve API contracts for Blender Actions."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from nifblend.bridge.action_curves import (
    action_fcurves,
    new_action_fcurve,
    select_action_slot,
)
from nifblend.ops.export_kf import NIFBLEND_OT_export_kf, _action_targets_armature
from nifblend.ops.import_kf import NIFBLEND_OT_import_kf


def _action():
    slots = [SimpleNamespace(identifier=name, users=lambda: []) for name in ("OBFirst", "OBSecond")]
    bags = [
        SimpleNamespace(fcurves=[SimpleNamespace(data_path=f'pose.bones["{bone}"].location')])
        for bone in ("Other", "Root")
    ]
    strip = SimpleNamespace(
        type="KEYFRAME", channelbags=bags, channelbag=lambda slot: bags[slots.index(slot)]
    )
    return SimpleNamespace(name="Action", slots=slots, layers=[SimpleNamespace(strips=[strip])])


def test_select_slot_uses_bound_owner_before_other_slot_users():
    action = _action()
    owner = SimpleNamespace(
        animation_data=SimpleNamespace(action=action, action_slot=action.slots[1])
    )
    action.slots[0].users = lambda: [owner]
    assert select_action_slot(action, owner=owner) is action.slots[1]


def test_select_slot_uses_single_owner_user_when_action_is_not_active():
    action = _action()
    owner = SimpleNamespace(animation_data=None)
    action.slots[1].users = lambda: [owner]
    assert select_action_slot(action, owner=owner) is action.slots[1]


def test_select_slot_rejects_ambiguous_owner_users():
    action = _action()
    owner = SimpleNamespace(animation_data=None)
    for slot in action.slots:
        slot.users = lambda: [owner]
    with pytest.raises(ValueError, match="Multiple Action slots animate this owner"):
        select_action_slot(action, owner=owner)


def test_action_fcurves_rejects_foreign_slot():
    with pytest.raises(ValueError, match="does not belong"):
        action_fcurves(_action(), slot=object())


def test_action_fcurves_rejects_explicit_slot_for_legacy_action():
    with pytest.raises(ValueError, match="legacy Action"):
        action_fcurves(SimpleNamespace(fcurves=[]), slot=object())


@pytest.mark.parametrize("layout", ["layers", "strips", "unsupported"])
def test_action_fcurves_rejects_unrepresentable_layout(layout):
    action = _action()
    if layout == "layers":
        action.layers.append(action.layers[0])
    elif layout == "strips":
        action.layers[0].strips.append(action.layers[0].strips[0])
    else:
        action.layers[0].strips[0].type = "UNKNOWN"
    with pytest.raises(ValueError, match="Action"):
        action_fcurves(action, slot=action.slots[0])


def test_empty_action_curve_access_does_not_create_slots_or_layers():
    action = SimpleNamespace(slots=[], layers=[])
    assert action_fcurves(action) == []
    assert action.slots == []
    assert action.layers == []


def test_missing_channelbag_returns_no_curves_without_creating_one():
    action = _action()
    lookup = Mock(return_value=None)
    action.layers[0].strips[0].channelbag = lookup
    assert action_fcurves(action, slot=action.slots[0]) == []
    lookup.assert_called_once_with(action.slots[0])


def test_new_curve_uses_channelbag_group_keyword():
    slot = SimpleNamespace(identifier="OBRig")
    curves = SimpleNamespace(new=Mock(return_value=object()))
    lookup = Mock(return_value=SimpleNamespace(fcurves=curves))
    action = SimpleNamespace(
        slots=[slot],
        layers=[SimpleNamespace(strips=[SimpleNamespace(type="KEYFRAME", channelbag=lookup)])],
    )
    created = new_action_fcurve(
        action, data_path='pose.bones["Root"].location', index=2, group="Root"
    )
    assert created is curves.new.return_value
    lookup.assert_called_once_with(slot, ensure=True)
    curves.new.assert_called_once_with(
        data_path='pose.bones["Root"].location', index=2, group_name="Root"
    )


def test_action_discovery_checks_every_slot():
    action = _action()
    assert _action_targets_armature(action, {"Root"})
    assert not _action_targets_armature(action, {"Missing"})


def test_all_linked_actions_discovers_slotted_action(monkeypatch):
    import bpy

    action = _action()
    monkeypatch.setattr(bpy, "data", SimpleNamespace(actions=[action]), raising=False)
    target = SimpleNamespace(
        animation_data=None, pose=SimpleNamespace(bones=[SimpleNamespace(name="Root")])
    )
    operator = NIFBLEND_OT_export_kf()
    operator.actions_mode = "ALL_FROM_ARMATURE"
    assert operator._collect_actions(target) == [action]


def test_import_assigns_action_and_its_sole_slot():
    action = _action()
    action.slots.pop()
    owner = SimpleNamespace(animation_data=None)

    def create_animation_data():
        owner.animation_data = SimpleNamespace(action=None, action_slot=None)
        return owner.animation_data

    owner.animation_data_create = create_animation_data
    NIFBLEND_OT_import_kf()._assign_action(owner, action)
    assert owner.animation_data.action is action
    assert owner.animation_data.action_slot is action.slots[0]
