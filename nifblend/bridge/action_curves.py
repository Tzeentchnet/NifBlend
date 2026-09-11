"""Slot-aware Action curve access shared by animation import and export."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

__all__ = ["action_fcurves", "iter_all_action_fcurves", "new_action_fcurve", "select_action_slot"]


def select_action_slot(action: Any, *, owner: Any = None, slot: Any = None) -> Any:
    """Select an explicit, owner-bound, or sole slot without guessing between owners."""
    if not hasattr(action, "slots"):
        if slot is not None:
            raise ValueError("A legacy Action has no slots")
        return None
    slots = list(action.slots)
    if slot is not None:
        if slot not in slots:
            raise ValueError("The requested slot does not belong to this Action")
        return slot
    if owner is not None:
        animation_data = getattr(owner, "animation_data", None)
        if getattr(animation_data, "action", None) == action:
            bound = getattr(animation_data, "action_slot", None)
            if bound is not None:
                return select_action_slot(action, slot=bound)
        matches = [candidate for candidate in slots if owner in candidate.users()]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(
                "Multiple Action slots animate this owner; assign the desired slot first"
            )
    if len(slots) > 1:
        raise ValueError("Multiple Action slots require an explicit slot or an owner-bound slot")
    if not slots:
        return None
    return slots[0]


def _keyframe_strip(action: Any, *, create: bool = False) -> Any:
    if len(action.layers) > 1:
        raise ValueError("Multiple Action layers must be baked before exporting")
    if not action.layers:
        if not create:
            return None
        action.layers.new(name="NifBlend")
    layer = action.layers[0]
    if len(layer.strips) > 1:
        raise ValueError("Multiple Action strips must be baked before exporting")
    if not layer.strips:
        if not create:
            return None
        layer.strips.new(type="KEYFRAME")
    strip = layer.strips[0]
    if strip.type != "KEYFRAME":
        raise ValueError(f"Unsupported Action strip type: {strip.type}")
    return strip


def action_fcurves(action: Any, *, owner: Any = None, slot: Any = None) -> list[Any]:
    """Read one slot's curves, leaving other slots and empty Actions untouched."""
    selected = select_action_slot(action, owner=owner, slot=slot)
    if not hasattr(action, "slots"):
        return list(action.fcurves)
    strip = _keyframe_strip(action)
    if selected is None or strip is None:
        return []
    channelbag = strip.channelbag(selected)
    return list(channelbag.fcurves) if channelbag is not None else []


def new_action_fcurve(action: Any, *, data_path: str, index: int, group: str) -> Any:
    """Create a pose-bone curve in a single OBJECT slot or a legacy test Action."""
    if not hasattr(action, "slots"):
        try:
            return action.fcurves.new(data_path=data_path, index=index, action_group=group)
        except TypeError:
            return action.fcurves.new(data_path=data_path, index=index)
    slot = select_action_slot(action)
    if slot is None:
        slot = action.slots.new(id_type="OBJECT", name=action.name)
    strip = _keyframe_strip(action, create=True)
    channelbag = strip.channelbag(slot, ensure=True)
    return channelbag.fcurves.new(data_path=data_path, index=index, group_name=group)


def iter_all_action_fcurves(action: Any) -> Iterator[Any]:
    """Inspect every slot for Action discovery, without combining them for export."""
    if not hasattr(action, "slots"):
        yield from action.fcurves
        return
    for layer in action.layers:
        for strip in layer.strips:
            if strip.type == "KEYFRAME":
                for channelbag in strip.channelbags:
                    yield from channelbag.fcurves
