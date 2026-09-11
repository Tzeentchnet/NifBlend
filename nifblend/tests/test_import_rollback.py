"""Failed single-file imports must not leave newly allocated Blender data."""

from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import BSTriShape
from nifblend.ops import import_nif


@dataclass(eq=False)
class _ID:
    name: str
    data: object = None
    selected: bool = False
    use_fake_user: bool = False

    def select_set(self, selected):
        self.selected = selected


class _IDs(list):
    def new(self, name, data=None):
        item = _ID(name=name, data=data)
        self.append(item)
        return item

    def remove(self, item, *, do_unlink=True):
        assert do_unlink
        super().remove(item)


class _Context:
    def __init__(self, data, active):
        self.data = data
        self.mode = "OBJECT"
        self.collection = SimpleNamespace(objects=SimpleNamespace(link=lambda _: None))
        self.view_layer = SimpleNamespace(objects=SimpleNamespace(active=active))

    @property
    def selected_objects(self):
        return [obj for obj in self.data.objects if obj.selected]


@pytest.fixture
def import_scene(monkeypatch, tmp_path):
    data = SimpleNamespace(
        **{
            kind: _IDs()
            for kind in (
                "objects",
                "meshes",
                "armatures",
                "materials",
                "images",
                "collections",
                "node_groups",
                "actions",
            )
        }
    )
    existing = {kind: items.new("Existing") for kind, items in vars(data).items()}
    existing["objects"].select_set(True)
    existing["materials"].use_fake_user = True
    existing["images"].colorspace_settings = SimpleNamespace(name="sRGB")
    data.user_map = lambda: {item: set() for kind in existing for item in getattr(data, kind)}

    def batch_remove(*, ids):
        for kind in existing:
            items = getattr(data, kind)
            for item in list(items):
                if item in ids:
                    items.remove(item)

    data.batch_remove = batch_remove
    context = _Context(data, existing["objects"])
    monkeypatch.setattr(import_nif.bpy, "data", data, raising=False)
    monkeypatch.setattr(import_nif.bpy, "context", context, raising=False)
    monkeypatch.setattr(import_nif, "get_prefs", lambda _: None)
    monkeypatch.setattr(import_nif, "compute_world_transforms", lambda _: {})
    monkeypatch.setattr(import_nif, "apply_profile_to_object", lambda *args, **kwargs: None)
    monkeypatch.setattr(import_nif, "_apply_shape_material_and_skin", lambda *args, **kwargs: None)
    monkeypatch.setattr(import_nif, "import_bstrishape", lambda *args: data.meshes.new("Imported"))
    table = SimpleNamespace(
        ctx=ReadContext(version=0x14020007, user_version=12, bs_version=100),
        blocks=[BSTriShape(), BSTriShape()],
    )
    monkeypatch.setattr(import_nif, "read_nif", lambda _: table)
    source = tmp_path / "failure.nif"
    source.write_bytes(b"")
    operator = import_nif.NIFBLEND_OT_import_nif()
    operator.filepath = str(source)
    reports = []
    operator.report = lambda levels, message: reports.append((levels, message))
    return SimpleNamespace(
        data=data, existing=existing, context=context, operator=operator, reports=reports
    )


def _assert_restored(scene):
    for kind, original in scene.existing.items():
        assert list(getattr(scene.data, kind)) == [original]
    assert scene.context.selected_objects == [scene.existing["objects"]]
    assert scene.context.view_layer.objects.active is scene.existing["objects"]
    assert scene.existing["images"].colorspace_settings.name == "sRGB"
    assert scene.existing["materials"].use_fake_user
    assert not any(levels == {"INFO"} for levels, _ in scene.reports)


def test_second_mesh_failure_rolls_back_new_data(import_scene, monkeypatch):
    scene = import_scene
    calls = 0

    def decode(shape, table):
        nonlocal calls
        calls += 1
        mesh = scene.data.meshes.new(f"Imported {calls}")
        if calls == 2:
            raise ValueError("injected mesh failure")
        return mesh

    monkeypatch.setattr(import_nif, "import_bstrishape", decode)
    assert scene.operator.execute(scene.context) == {"CANCELLED"}
    assert calls == 2
    _assert_restored(scene)
    assert any(
        levels == {"ERROR"} and "injected mesh failure" in message
        for levels, message in scene.reports
    )


@pytest.mark.parametrize(
    "kind",
    [
        "objects",
        "meshes",
        "armatures",
        "materials",
        "images",
        "collections",
        "node_groups",
        "actions",
    ],
)
def test_nested_allocation_failure_preserves_existing_data(import_scene, monkeypatch, kind):
    scene = import_scene

    def fail_attachment(*args, **kwargs):
        created = getattr(scene.data, kind).new("Existing")
        created.use_fake_user = True
        scene.existing["images"].colorspace_settings.name = "Non-Color"
        scene.existing["objects"].select_set(False)
        scene.context.view_layer.objects.active = None
        raise RuntimeError("injected attachment failure")

    monkeypatch.setattr(import_nif, "_apply_shape_material_and_skin", fail_attachment)
    assert scene.operator.execute(scene.context) == {"CANCELLED"}
    _assert_restored(scene)


def test_cancelled_import_rolls_back_allocations(import_scene, monkeypatch):
    scene = import_scene

    def cancel(self, context, table):
        scene.data.collections.new("Empty LOD collection")
        scene.data.materials.new("Unused material")
        return {"CANCELLED"}

    monkeypatch.setattr(import_nif.NIFBLEND_OT_import_nif, "_import_table", cancel)
    assert scene.operator.execute(scene.context) == {"CANCELLED"}
    _assert_restored(scene)


def test_successful_import_keeps_new_data(import_scene):
    scene = import_scene
    assert scene.operator.execute(scene.context) == {"FINISHED"}
    assert len(scene.data.meshes) == len(scene.data.objects) == 3
    assert any(levels == {"INFO"} for levels, _ in scene.reports)
    assert not any(levels == {"ERROR"} for levels, _ in scene.reports)


@pytest.mark.parametrize("stage", ["read", "inventory", "setup"])
def test_preconstruction_failure_does_not_modify_scene(import_scene, monkeypatch, stage):
    scene = import_scene

    def fail(*args):
        raise ValueError("injected setup failure")

    owner, attribute = {
        "read": (import_nif, "read_nif"),
        "inventory": (scene.data, "user_map"),
        "setup": (import_nif, "compute_world_transforms"),
    }[stage]
    monkeypatch.setattr(owner, attribute, fail)
    assert scene.operator.execute(scene.context) == {"CANCELLED"}
    _assert_restored(scene)
    assert any("injected setup failure" in message for _, message in scene.reports)


def test_cleanup_failure_is_reported_with_original_error(import_scene, monkeypatch):
    scene = import_scene

    def fail_attachment(*args, **kwargs):
        scene.existing["images"].colorspace_settings.name = "Non-Color"
        scene.existing["objects"].select_set(False)
        scene.context.view_layer.objects.active = None
        raise ValueError("original failure")

    def fail_cleanup(*, ids):
        raise RuntimeError("cleanup failure")

    monkeypatch.setattr(import_nif, "_apply_shape_material_and_skin", fail_attachment)
    monkeypatch.setattr(scene.data, "batch_remove", fail_cleanup)
    assert scene.operator.execute(scene.context) == {"CANCELLED"}
    errors = [message for levels, message in scene.reports if levels == {"ERROR"}]
    assert len(errors) == 2
    assert "cleanup failure" in errors[0] and "partial data" in errors[0]
    assert "original failure" in errors[1]
    assert scene.context.selected_objects == [scene.existing["objects"]]
    assert scene.context.view_layer.objects.active is scene.existing["objects"]
    assert scene.existing["images"].colorspace_settings.name == "sRGB"


def test_import_rejects_edit_mode_without_reading(import_scene, monkeypatch):
    scene = import_scene
    scene.context.mode = "EDIT_MESH"

    def reject_read(*args):
        pytest.fail("An edit-mode import must stop before reading")

    monkeypatch.setattr(import_nif, "read_nif", reject_read)
    assert scene.operator.execute(scene.context) == {"CANCELLED"}
    _assert_restored(scene)
    assert scene.context.mode == "EDIT_MESH"
    assert "Object Mode" in scene.reports[0][1]


def test_failed_armature_leaves_edit_mode_before_removing_ids(import_scene, monkeypatch):
    scene = import_scene
    remove = scene.data.batch_remove

    def fail_attachment(*args, **kwargs):
        rig = scene.data.objects.new("Imported rig", scene.data.armatures.new("Imported rig"))
        scene.context.view_layer.objects.active = rig
        scene.context.mode = "EDIT_ARMATURE"
        raise ValueError("injected bone failure")

    def mode_set(*, mode):
        assert mode == "OBJECT"
        scene.context.mode = mode

    def check_remove(*, ids):
        assert scene.context.mode == "OBJECT"
        remove(ids=ids)

    monkeypatch.setattr(import_nif, "_apply_shape_material_and_skin", fail_attachment)
    monkeypatch.setattr(scene.data, "batch_remove", check_remove)
    monkeypatch.setattr(
        import_nif.bpy,
        "ops",
        SimpleNamespace(object=SimpleNamespace(mode_set=mode_set)),
        raising=False,
    )
    assert scene.operator.execute(scene.context) == {"CANCELLED"}
    _assert_restored(scene)
    assert scene.context.mode == "OBJECT"
