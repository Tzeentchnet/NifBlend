"""Experimental material reload publishes only fully built, stamped materials."""

from types import SimpleNamespace

import pytest

from nifblend.bridge.material_in import MaterialData
from nifblend.bridge.material_props import get_starfield_material_path, set_starfield_material_path
from nifblend.ops import games_starfield


@pytest.fixture
def material_reload(monkeypatch):
    class Material(SimpleNamespace):
        __hash__ = object.__hash__

    old = Material(name="Original", users=0, use_fake_user=True)
    set_starfield_material_path(old, "sample.mat")
    obj = SimpleNamespace(type="MESH", data=SimpleNamespace(materials=[old], users=1))
    context = SimpleNamespace(active_object=obj, mode="OBJECT")
    ids = [old]
    removed = []
    reports = []

    def build(*args, **kwargs):
        new = Material(name="Replacement", users=1)
        ids.append(new)
        return new

    monkeypatch.setattr(games_starfield, "get_prefs", lambda _: SimpleNamespace())
    monkeypatch.setattr(games_starfield, "data_root_for", lambda *_: "fixture")
    monkeypatch.setattr(
        games_starfield, "load_starfield_material", lambda *args, **kwargs: MaterialData("Test")
    )
    monkeypatch.setattr(games_starfield, "material_data_to_blender", build)
    monkeypatch.setattr(
        games_starfield.bpy,
        "data",
        SimpleNamespace(
            user_map=lambda: dict.fromkeys(ids),
            batch_remove=lambda *, ids: [removed.append(item) for item in ids],
            materials=SimpleNamespace(remove=removed.append),
        ),
        raising=False,
    )
    operator = games_starfield.NIFBLEND_OT_starfield_reload_material()
    operator.report = lambda level, text: reports.append(text)
    return SimpleNamespace(
        old=old,
        obj=obj,
        context=context,
        ids=ids,
        removed=removed,
        operator=operator,
        build=build,
        reports=reports,
    )


@pytest.mark.parametrize("stage", ["graph", "stamp"])
def test_material_failure_rolls_back_new_ids(material_reload, monkeypatch, stage):
    state = material_reload
    name = "material_data_to_blender" if stage == "graph" else "set_starfield_material_path"
    original = getattr(games_starfield, name)

    def fail(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("injected material failure")

    monkeypatch.setattr(games_starfield, name, fail)
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.obj.data.materials == [state.old]
    assert state.removed == state.ids[1:]
    assert state.old not in state.removed
    assert any("injected material failure" in text for text in state.reports)


def test_material_reload_retains_fake_user_and_stamp(material_reload):
    state = material_reload
    assert state.operator.execute(state.context) == {"FINISHED"}
    assert get_starfield_material_path(state.obj.data.materials[0]) == "sample.mat"
    assert state.old not in state.removed


def test_material_reload_rejects_edit_mode(material_reload):
    state = material_reload
    state.context.mode = "EDIT_MESH"
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.ids == [state.old] and not state.removed
