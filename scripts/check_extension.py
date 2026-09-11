"""Build and smoke-test the installed extension in an isolated Blender profile.

Run with project Python; no pytest installation inside Blender is required.
Usage: python scripts/check_extension.py [--blender PATH] [--gui]
"""

from __future__ import annotations

import argparse
import importlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import traceback
import zipfile
from collections import Counter
from collections.abc import Generator
from dataclasses import fields
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "bl_ext.nifblend_smoke.nifblend"
BOUNDARY_VALUES = (0, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF)


def _check_installed(profile: Path) -> Generator[None, None, dict]:
    import addon_utils
    import bpy

    for resource in ("CONFIG", "SCRIPTS"):
        expected = profile / resource.lower()
        assert expected.is_dir()
        assert Path(bpy.utils.user_resource(resource)).resolve() == expected.resolve()
    assert Path(tempfile.gettempdir()).resolve() == (profile / "temp").resolve()
    sys.modules["nifblend"] = None
    archive = profile / "nifblend.zip"
    with zipfile.ZipFile(archive) as package:
        names = package.namelist()
    assert "scripts/blender_export.pas" in names
    assert "__init__.py" in names and "blender_manifest.toml" in names
    assert not any("__pycache__" in name or name.startswith("tests/") for name in names)
    assert not any(
        Path(name).suffix.lower() in {".nif", ".mesh", ".dds", ".blend", ".dll", ".png"}
        for name in names
    )
    repository = bpy.context.preferences.extensions.repos.new(
        name="NifBlend Smoke Test",
        module="nifblend_smoke",
        custom_directory=str(profile / "extensions"),
    )
    assert Path(repository.directory).resolve().is_relative_to(profile)
    status = bpy.ops.extensions.package_install_files(
        directory=str(profile),
        files=[{"name": archive.name}],
        repo=repository.module,
        enable_on_install=True,
    )
    assert status == {"FINISHED"}
    extension = importlib.import_module(PACKAGE_NAME)
    assert Path(extension.__file__).resolve().is_relative_to(profile / "extensions")

    def check_enabled() -> None:
        assert PACKAGE_NAME in bpy.context.preferences.addons
        assert extension.preferences.ADDON_PACKAGE == PACKAGE_NAME
        assert extension.preferences.get_prefs() is not None
        assert hasattr(bpy.types.Mesh, "nifblend_shape")
        assert hasattr(bpy.types.Action, "nifblend")
        assert all(cls.is_registered for cls in extension._CLASSES)

    def cycle_registration() -> None:
        addon_utils.disable(PACKAGE_NAME, default_set=True)
        assert PACKAGE_NAME not in bpy.context.preferences.addons
        assert not hasattr(bpy.types.Mesh, "nifblend_shape")
        assert not hasattr(bpy.types.Action, "nifblend")
        assert not any(cls.is_registered for cls in extension._CLASSES)
        assert addon_utils.enable(PACKAGE_NAME, default_set=True) is extension
        check_enabled()

    check_enabled()
    cycle_registration()
    mesh_in = importlib.import_module(PACKAGE_NAME + ".bridge.mesh_in")
    mesh_props = extension.mesh_props
    fallout = importlib.import_module(PACKAGE_NAME + ".bridge.games.fallout")
    records = []
    for value in BOUNDARY_VALUES:
        mesh = bpy.data.meshes.new(f"NifBlend uint32 {value:08X}")
        mesh.use_fake_user = True
        assert mesh.nifblend_shape.segments.add().parent_array_index == -1
        segments = mesh_in.MeshSegments(
            num_primitives=value,
            total_segments=1,
            segments=[
                mesh_in.MeshSegment(
                    start_index=value,
                    num_primitives=value,
                    parent_array_index=value,
                    sub_segments=[mesh_in.MeshSubSegment(value, value, value, value)],
                )
            ],
        )
        link = fallout.ExternalMeshLink(
            lod_index=0,
            mesh_path="meshes/smoke.mesh",
            num_verts=value,
            indices_size=value,
            flags=value,
        )
        mesh_props.apply_segments_to_mesh(mesh, segments)
        mesh_props.apply_fo76_slots_to_mesh(mesh, fallout.normalise_fo76_slots([link]))
        mesh.nifblend_shape.starfield_lod_index = 2
        mesh.nifblend_shape.starfield_internal_lod_index = 1
        mesh.nifblend_shape.starfield_bone_names = '["Chest", "Arm"]'
        assert mesh_props.read_segments_from_mesh(mesh) == segments
        assert mesh_props.read_fo76_slots_from_mesh(mesh) == [link]
        records.append((mesh.name, segments, link))

    material_in = importlib.import_module(PACKAGE_NAME + ".bridge.material_in")
    material_records = []
    for value in BOUNDARY_VALUES:
        data = material_in.MaterialData(
            name=f"NifBlend material flags {value:08X}",
            shader_flags_1=value,
            shader_flags_2=value ^ 0xFFFFFFFF,
        )
        material = material_in.material_data_to_blender(data, bpy=bpy)
        material.use_fake_user = True
        material_records.append((material.name, data.shader_flags_1, data.shader_flags_2))
    _check_material_flag_values(extension, material_records)

    blend_path = profile / "metadata.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend_path)) == {"FINISHED"}
    yield
    assert bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False) == {"FINISHED"}
    yield
    for name, segments, link in records:
        mesh = bpy.data.meshes[name]
        assert mesh_props.read_segments_from_mesh(mesh) == segments
        assert mesh_props.read_fo76_slots_from_mesh(mesh) == [link]
        assert mesh.nifblend_shape.starfield_lod_index == 2
        assert mesh.nifblend_shape.starfield_internal_lod_index == 1
        assert json.loads(mesh.nifblend_shape.starfield_bone_names) == ["Chest", "Arm"]
    _check_material_flag_values(extension, material_records)
    cycle_registration()
    for name, segments, link in records:
        assert mesh_props.read_segments_from_mesh(bpy.data.meshes[name]) == segments
        assert mesh_props.read_fo76_slots_from_mesh(bpy.data.meshes[name]) == [link]
        assert bpy.data.meshes[name].nifblend_shape.starfield_lod_index == 2
        assert bpy.data.meshes[name].nifblend_shape.starfield_internal_lod_index == 1
        assert json.loads(bpy.data.meshes[name].nifblend_shape.starfield_bone_names) == [
            "Chest",
            "Arm",
        ]
    _check_material_flag_values(extension, material_records)

    destination = profile / "exported_script"
    assert bpy.ops.nifblend.export_xedit_pas(directory=str(destination)) == {"FINISHED"}
    expected_text = extension.export_xedit_pas.load_pas_text()
    assert (destination / "blender_export.pas").read_text(encoding="utf-8") == expected_text
    export_checks = _check_export_failure_preservation(profile, extension)
    animation_checks = _check_animation_round_trip(profile, extension)
    geometry_checks = _check_static_mesh_layout(profile, extension)
    skin_checks = _check_skinned_mesh_layout(profile, extension)
    bind_checks = _check_skin_bind_transforms(profile, extension)
    import_checks = _check_import_failure_rollback(profile, extension)
    batch_cell_checks = _check_batch_cell_import_rollback(profile, extension)
    geometry_selection = _check_geometry_selection(profile, extension)
    transform_checks = _check_batch_cell_transforms(profile, extension)
    starfield_reload_checks = _check_starfield_reload(profile, extension)
    starfield_material_checks = _check_starfield_materials(profile, extension)
    assert sys.modules["nifblend"] is None
    assert not any(name.startswith("nifblend.") for name in sys.modules)
    return {
        "ok": True,
        "blender": bpy.app.version_string,
        "background": bpy.app.background,
        "package": PACKAGE_NAME,
        "zip_entries": len(names),
        "registration_cycles": 2,
        "uint32_values": list(BOUNDARY_VALUES),
        "metadata_save_reopen": True,
        "material_uint32_flags": {
            "values": list(BOUNDARY_VALUES),
            "save_reopen": True,
            "shader_round_trip": True,
        },
        "xedit_export": True,
        "export_failure_preservation": export_checks,
        "animation_round_trip": animation_checks,
        "static_mesh_layout": geometry_checks,
        "skinned_mesh_layout": skin_checks,
        "skin_bind_transforms": bind_checks,
        "import_failure_rollback": import_checks,
        "batch_cell_import_rollback": batch_cell_checks,
        "batch_cell_geometry_selection": geometry_selection,
        "batch_cell_source_transforms": transform_checks,
        "starfield_mesh_reload": starfield_reload_checks,
        "starfield_materials": starfield_material_checks,
    }


def _check_starfield_reload_object(obj, extension: ModuleType) -> dict:
    import bpy
    import numpy as np

    module = importlib.import_module(extension.__name__ + ".ops.games_starfield")
    mesh_props = extension.mesh_props
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    palette = json.loads(obj.data.nifblend_shape.starfield_bone_names)
    assert palette
    links = mesh_props.read_fo76_slots_from_mesh(obj.data)
    assert links
    source_lod = obj.data.nifblend_shape.starfield_lod_index

    def signature(target):
        return {
            "positions": [tuple(vertex.co) for vertex in target.data.vertices],
            "triangles": [tuple(face.vertices) for face in target.data.polygons],
            "normals": [tuple(normal.vector) for normal in target.data.corner_normals],
            "uvs": [tuple(loop.uv) for loop in target.data.uv_layers.active.data],
            "weights": [
                sorted(
                    (target.vertex_groups[item.group].name, item.weight) for item in vertex.groups
                )
                for vertex in target.data.vertices
            ],
        }

    initial = signature(obj)
    obj.vertex_groups.new(name="ReloadCustom").add([0], 0.375, "REPLACE")
    initial["weights"][0] = sorted([*initial["weights"][0], ("ReloadCustom", 0.375)])
    obj.vertex_groups.active_index = len(obj.vertex_groups) - 1
    bpy.ops.object.vertex_group_move(direction="UP")
    names = [group.name for group in obj.vertex_groups]
    active_group = obj.vertex_groups.active_index
    obj.vertex_groups[palette[0]].lock_weight = True
    obj.vertex_groups[palette[0]].add([0], 0.125, "REPLACE")
    materials = [bpy.data.materials.new(f"ReloadMaterial{index}") for index in range(2)] + [None]
    obj.data.materials.clear()
    for material in materials:
        obj.data.materials.append(material)
    override = bpy.data.materials.new("ReloadObjectMaterial")
    obj.material_slots[1].link = "OBJECT"
    obj.material_slots[1].material = override
    obj.active_material_index = 1
    for index, polygon in enumerate(obj.data.polygons):
        polygon.material_index = index % len(materials)
    face_materials = [face.material_index for face in obj.data.polygons]
    world = np.array(obj.matrix_world)
    parent = obj.parent
    modifier = obj.modifiers.new("ReloadExistingModifier", "ARMATURE")
    sibling = obj.copy()
    bpy.context.collection.objects.link(sibling)
    sibling_state = signature(sibling)
    source_mesh = obj.data
    original_objects = set(bpy.data.objects)
    for _ in range(2):
        assert bpy.ops.nifblend.starfield_reload_external_mesh() == {"FINISHED"}
        bpy.context.view_layer.update()
        assert signature(obj) == initial
        assert signature(sibling) == sibling_state
        assert sibling.data == source_mesh
        assert [group.name for group in obj.vertex_groups] == names
        assert obj.vertex_groups.active_index == active_group
        assert obj.vertex_groups[palette[0]].lock_weight
        assert obj.parent == parent and modifier in obj.modifiers[:]
        np.testing.assert_array_equal(obj.matrix_world, world)
        assert list(obj.data.materials) == materials
        assert obj.material_slots[1].link == "OBJECT"
        assert obj.material_slots[1].material == override
        assert obj.active_material_index == 1
        assert [face.material_index for face in obj.data.polygons] == face_materials
        assert mesh_props.read_fo76_slots_from_mesh(obj.data) == links
        assert obj.data.nifblend_shape.starfield_lod_index == source_lod
        assert json.loads(obj.data.nifblend_shape.starfield_bone_names) == palette
        assert set(bpy.data.objects) == original_objects
        assert bpy.context.active_object == obj and obj.select_get()
        assert all(face.use_smooth for face in obj.data.polygons)

    def check_cancelled(message):
        previous_ids = set(bpy.data.user_map())
        previous_mesh = obj.data
        before = signature(obj)
        sibling_before = signature(sibling)
        try:
            status = bpy.ops.nifblend.starfield_reload_external_mesh()
        except RuntimeError as exc:
            assert message in str(exc)
        else:
            assert status == {"CANCELLED"}
        assert obj.data == previous_mesh and signature(obj) == before
        assert signature(sibling) == sibling_before
        assert set(bpy.data.user_map()) == previous_ids
        assert bpy.context.active_object == obj and obj.select_get()

    failures = []
    for target in ("mesh_data_to_blender", "apply_skin_to_object"):
        original = getattr(module, target)

        def fail(*args, original=original, **kwargs):
            original(*args, **kwargs)
            raise RuntimeError("injected Starfield reload failure")

        with patch.object(module, target, side_effect=fail):
            check_cancelled("injected Starfield reload failure")
        failures.append(target)
    selected_slot = obj.data.nifblend_shape.fo76_slots[source_lod]
    saved_path = selected_slot.mesh_path
    try:
        selected_slot.mesh_path = "missing-reload-sample"
        check_cancelled("unresolved mesh path")
    finally:
        selected_slot.mesh_path = saved_path
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        check_cancelled("Switch to Object Mode")
        assert bpy.context.mode == "EDIT_MESH"
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    obj.shape_key_add(name="Basis")
    try:
        check_cancelled("discard shape keys")
        assert obj.data.shape_keys is not None
    finally:
        obj.shape_key_clear()
    return {
        "reloads": 2,
        "vertices": len(obj.data.vertices),
        "bone_names": len(palette),
        "source_lod": source_lod,
        "geometry_normals_uv_weights_exact": True,
        "materials_custom_groups_sibling_preserved": True,
        "rollback": failures,
        "guards": ["missing_sidecar", "edit_mode", "shape_keys"],
    }


def _check_starfield_materials(profile: Path, extension: ModuleType) -> list[dict]:
    import bpy

    module = importlib.import_module(extension.__name__ + ".ops.games_starfield")
    importer = importlib.import_module(extension.__name__ + ".ops.import_nif")
    adapter = importlib.import_module(extension.__name__ + ".bridge.games.starfield_material")
    snapshots = importlib.import_module(extension.__name__ + ".bridge.import_snapshot")
    profiles = importlib.import_module(extension.__name__ + ".bridge.object_props")
    versions = importlib.import_module(extension.__name__ + ".format.versions")
    prefs = extension.preferences.get_prefs()
    previous_root = prefs.starfield_data
    root = profile / "starfield_materials"
    root.mkdir()
    payload = {
        "Roughness": 0,
        "Metalness": 0,
        "EmissiveIntensity": 0,
        "Textures": {
            channel: "Starfield Shared" for channel in ("BaseColor", "Roughness", "Metallic")
        },
    }
    (root / "sample.mat").write_text(json.dumps(payload), encoding="utf-8")
    results = []
    try:
        prefs.starfield_data = str(root)
        for object_linked in (False, True):
            snapshot = snapshots.ImportSnapshot(bpy, bpy.context)
            before = set(bpy.data.user_map())
            try:
                image = bpy.data.images.new("Starfield Shared", width=1, height=1)
                image.pixels[:] = [0.25, 0.5, 0.75, 1]
                pixels = tuple(image.pixels)
                mesh = bpy.data.meshes.new("MaterialReloadMesh")
                mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
                base = bpy.data.materials.new("MaterialReloadBase")
                mesh.materials.append(base)
                obj = bpy.data.objects.new("MaterialReload", mesh)
                bpy.context.collection.objects.link(obj)
                profiles.apply_profile_to_object(obj, profile=versions.GameProfile.STARFIELD)
                group = obj.vertex_groups.new(name="Bone")
                group.add([0, 1, 2], 0.75, "REPLACE")
                group.lock_weight = True
                sibling = obj.copy()
                bpy.context.collection.objects.link(sibling)
                old = bpy.data.materials.new("MaterialOverride") if object_linked else base
                old.use_fake_user = True
                module.set_starfield_material_path(old, "sample.mat")
                if object_linked:
                    obj.material_slots[0].link = "OBJECT"
                    obj.material_slots[0].material = old
                bpy.ops.object.select_all(action="DESELECT")
                obj.select_set(True)
                bpy.context.view_layer.objects.active = obj
                assert module.NIFBLEND_OT_starfield_reload_material.poll(bpy.context)
                for _ in range(2):
                    assert bpy.ops.nifblend.starfield_reload_material() == {"FINISHED"}
                    material = obj.material_slots[0].material
                    assert material != old
                    assert module.get_starfield_material_path(material) == "sample.mat"
                    bsdf = next(
                        node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"
                    )
                    assert bsdf.inputs["Roughness"].default_value == 0
                    assert bsdf.inputs["Metallic"].default_value == 0
                    assert bsdf.inputs["Emission Strength"].default_value == 0
                    assert bsdf.inputs["Base Color"].links[0].from_node.image == image
                    for channel in ("Roughness", "Metallic"):
                        data_image = bsdf.inputs[channel].links[0].from_node.image
                        assert data_image != image
                        assert data_image.colorspace_settings.name == "Non-Color"
                        assert tuple(data_image.pixels) == pixels
                    assert (
                        image.colorspace_settings.name == "sRGB" and tuple(image.pixels) == pixels
                    )
                    assert sibling.data == mesh and sibling.material_slots[0].material == base
                    assert (obj.data == mesh) == object_linked
                    assert obj.material_slots[0].link == ("OBJECT" if object_linked else "DATA")
                    assert obj.vertex_groups[0].name == "Bone" and obj.vertex_groups[0].lock_weight
                    assert all(vertex.groups[0].weight == 0.75 for vertex in obj.data.vertices)
                    assert old.use_fake_user
                for name in ("material_data_to_blender", "set_starfield_material_path"):
                    original = getattr(module, name)
                    previous = set(bpy.data.user_map())
                    previous_mesh = obj.data
                    previous_material = obj.material_slots[0].material

                    def fail(*args, original=original, **kwargs):
                        original(*args, **kwargs)
                        raise RuntimeError("injected material failure")

                    with patch.object(module, name, side_effect=fail):
                        try:
                            status = bpy.ops.nifblend.starfield_reload_material()
                        except RuntimeError as exc:
                            assert "injected material failure" in str(exc)
                        else:
                            assert status == {"CANCELLED"}
                    assert set(bpy.data.user_map()) == previous
                    assert (
                        obj.data == previous_mesh
                        and obj.material_slots[0].material == previous_material
                    )
                    assert (
                        tuple(image.pixels) == pixels and image.colorspace_settings.name == "sRGB"
                    )
                    assert bpy.context.view_layer.objects.active == obj and obj.select_get()
                results.append(
                    {
                        "object_linked": object_linked,
                        "reloads": 2,
                        "pbr_links_pixels_weights_exact": True,
                        "sibling_fake_user_preserved": True,
                        "graph_stamp_failure_cleanup": True,
                    }
                )
            finally:
                snapshot.rollback()
            assert set(bpy.data.user_map()) == before
        prefs.starfield_data = str(profile / "reload_starfield")
        source = profile / "reload_starfield" / "folder_source.nif"
        for stage in ("material", "skin"):
            snapshot = snapshots.ImportSnapshot(bpy, bpy.context)
            before = set(bpy.data.user_map())
            name = "material_data_to_blender" if stage == "material" else "apply_skin_to_object"
            original = getattr(importer, name)

            def fail(*args, original=original, **kwargs):
                original(*args, **kwargs)
                raise RuntimeError("injected Starfield attachment failure")

            try:
                with (
                    patch.object(importer, name, side_effect=fail),
                    patch.object(
                        importer,
                        "load_bsgeometry_material",
                        return_value=(adapter.decode_starfield_material(payload), None),
                    ),
                ):
                    try:
                        status = bpy.ops.nifblend.import_nif(filepath=str(source))
                    except RuntimeError as exc:
                        assert stage == "skin" and "injected Starfield attachment failure" in str(
                            exc
                        )
                        status = {"CANCELLED"}
                if stage == "material":
                    assert status == {"FINISHED"}
                    created = set(bpy.data.user_map()) - before
                    assert not any(
                        isinstance(item, (bpy.types.Material, bpy.types.Image)) for item in created
                    )
                else:
                    assert status == {"CANCELLED"} and set(bpy.data.user_map()) == before
                results.append({"single_import_failure": stage, "cleanup": True})
            finally:
                snapshot.rollback()
    finally:
        prefs.starfield_data = previous_root
    return results


def _check_starfield_internal_lods(obj, extension: ModuleType) -> list[dict]:
    from dataclasses import replace

    import bpy
    import numpy as np

    codec = importlib.import_module(extension.__name__ + ".format.starfield_mesh")
    bridge = importlib.import_module(extension.__name__ + ".bridge.games.starfield")
    mesh_bridge = importlib.import_module(extension.__name__ + ".bridge.mesh_in")
    assets = importlib.import_module(extension.__name__ + ".bridge.external_assets")
    prefs = extension.preferences.get_prefs()
    resolver = assets.PrefsExternalAssetResolver(data_root=prefs.starfield_data)
    shape = obj.data.nifblend_shape
    source_slot = shape.starfield_lod_index
    refs = extension.mesh_props.read_fo76_slots_from_mesh(obj.data)
    link = next(link for link in refs if link.lod_index == source_slot)
    with Path(resolver.resolve_mesh(link.mesh_path)).open("rb") as stream:
        decoded = codec.read_starfield_mesh(stream)
    assert len(decoded.lods) == 2

    def vertex_signature(target):
        return {
            "positions": [tuple(vertex.co) for vertex in target.data.vertices],
            "groups": [group.name for group in target.vertex_groups],
            "weights": [
                sorted(
                    (target.vertex_groups[item.group].name, item.weight) for item in vertex.groups
                )
                for vertex in target.data.vertices
            ],
            "world": [tuple(row) for row in target.matrix_world],
            "palette": target.data.nifblend_shape.starfield_bone_names,
        }

    bpy.context.view_layer.update()
    expected = vertex_signature(obj)
    original = obj.data
    base_triangles = [tuple(face.vertices) for face in original.polygons]
    meshes_before = len(bpy.data.meshes)
    objects_before = len(bpy.data.objects)
    sibling = obj.copy()
    bpy.context.collection.objects.link(sibling)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    results = []
    try:
        for internal_lod in (1, 1, 2, 2, 0):
            triangles = (
                decoded.triangles if internal_lod == 0 else decoded.lods[internal_lod - 1].triangles
            )
            source = replace(decoded, triangles=triangles)
            reference = mesh_bridge.mesh_data_to_blender(
                bridge.starfield_mesh_to_mesh_data(source, name="InternalLODReference"),
                smooth_faces=True,
            )
            try:
                obj.data.nifblend_shape.starfield_internal_lod_index = internal_lod
                assert bpy.ops.nifblend.starfield_reload_external_mesh() == {"FINISHED"}
                np.testing.assert_array_equal(
                    [tuple(face.vertices) for face in obj.data.polygons], triangles
                )
                assert [tuple(loop.uv) for loop in obj.data.uv_layers.active.data] == [
                    tuple(loop.uv) for loop in reference.uv_layers.active.data
                ]
                assert [tuple(normal.vector) for normal in obj.data.corner_normals] == [
                    tuple(normal.vector) for normal in reference.corner_normals
                ]
                assert vertex_signature(obj) == expected
                assert vertex_signature(sibling) == expected and sibling.data == original
                assert [tuple(face.vertices) for face in sibling.data.polygons] == base_triangles
                assert extension.mesh_props.read_fo76_slots_from_mesh(obj.data) == refs
                assert obj.data.nifblend_shape.starfield_lod_index == source_slot
                assert obj.data.nifblend_shape.starfield_internal_lod_index == internal_lod
                assert all(face.use_smooth for face in obj.data.polygons)
                results.append(
                    {
                        "internal_lod": internal_lod,
                        "vertices": len(obj.data.vertices),
                        "triangles": len(obj.data.polygons),
                        "indices_uv_normals_weights_exact": True,
                    }
                )
            finally:
                bpy.data.meshes.remove(reference)
            assert len(bpy.data.meshes) == meshes_before + 1
            assert len(bpy.data.objects) == objects_before + 1
        obj.data.nifblend_shape.starfield_internal_lod_index = 9
        previous = set(bpy.data.user_map())
        current = obj.data
        try:
            status = bpy.ops.nifblend.starfield_reload_external_mesh()
        except RuntimeError as exc:
            assert "Unavailable internal LOD" in str(exc)
        else:
            assert status == {"CANCELLED"}
        assert obj.data == current and set(bpy.data.user_map()) == previous
        assert vertex_signature(obj) == expected
    finally:
        obj.data.nifblend_shape.starfield_internal_lod_index = 0
        bpy.data.objects.remove(sibling, do_unlink=True)
        if original.users == 0 and not original.use_fake_user:
            bpy.data.meshes.remove(original)
    assert len(bpy.data.meshes) == meshes_before
    assert len(bpy.data.objects) == objects_before
    return results


def _check_starfield_reload(profile: Path, extension: ModuleType) -> dict:
    import bpy
    import numpy as np

    codec = importlib.import_module(extension.__name__ + ".format.starfield_mesh")
    bridge = importlib.import_module(extension.__name__ + ".bridge.games.starfield")
    mesh_bridge = importlib.import_module(extension.__name__ + ".bridge.mesh_in")
    skin_bridge = importlib.import_module(extension.__name__ + ".bridge.skin_in")
    fallout = importlib.import_module(extension.__name__ + ".bridge.games.fallout")
    profiles = importlib.import_module(extension.__name__ + ".bridge.object_props")
    versions = importlib.import_module(extension.__name__ + ".format.versions")
    prefs = extension.preferences.get_prefs()
    previous_root = prefs.starfield_data
    previous_ids = set(bpy.data.user_map())
    root = profile / "reload_starfield"
    root.mkdir()
    source = codec.StarfieldMeshData(
        magic=2,
        scale=2,
        num_weights_per_vertex=2,
        positions=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], dtype=np.float32),
        triangles=np.array([[0, 1, 2], [1, 3, 2]], dtype=np.uint32),
        uv=np.array([[0, 0], [1, 0], [0, 1], [1, 1]], dtype=np.float32),
        normals=np.array([[0, 0, 1]] * 4, dtype=np.float32),
        bone_indices=np.array([[0, 1]] * 4, dtype=np.uint16),
        bone_weights=np.array([[1, 0], [0.75, 0.25], [0.25, 0.75], [0, 1]], dtype=np.float32),
        lods=[
            codec.StarfieldMeshLOD(0, 3, triangles=np.array([[0, 3, 2]], dtype=np.uint32)),
            codec.StarfieldMeshLOD(0, 3, triangles=np.array([[1, 2, 3]], dtype=np.uint32)),
        ],
    )
    path = root / "sample.mesh"
    with path.open("wb") as stream:
        codec.write_starfield_mesh(stream, source)
    with path.open("rb") as stream:
        mesh_data = bridge.starfield_mesh_to_mesh_data(
            codec.read_starfield_mesh(stream), name="Reload"
        )
    try:
        prefs.starfield_data = str(root)
        mesh = mesh_bridge.mesh_data_to_blender(mesh_data, smooth_faces=True)
        obj = bpy.data.objects.new("StarfieldReload", mesh)
        bpy.context.collection.objects.link(obj)
        parent = bpy.data.objects.new("ReloadParent", None)
        bpy.context.collection.objects.link(parent)
        parent.location = (2, -3, 4)
        obj.parent = parent
        obj.location = (7, 8, -9)
        obj.rotation_euler = (0.2, 0.3, -0.4)
        obj.scale = (2, 2, 2)
        bpy.context.view_layer.update()
        profiles.apply_profile_to_object(obj, profile=versions.GameProfile.STARFIELD)
        links = [fallout.ExternalMeshLink(2, "sample", 4, 6, 0x80000000)]
        extension.mesh_props.apply_fo76_slots_to_mesh(mesh, fallout.normalise_fo76_slots(links))
        mesh.nifblend_shape.starfield_lod_index = 2
        mesh.nifblend_shape.starfield_bone_names = json.dumps(["Chest", "Arm"])
        skin_bridge.apply_skin_to_object(
            bridge.starfield_skin_to_skin_data(mesh_data, ["Chest", "Arm"]), obj
        )
        internal_lods = _check_starfield_internal_lods(obj, extension)
        reload_checks = _check_starfield_reload_object(obj, extension)
        reload_checks["internal_lods"] = internal_lods
        reader = importlib.import_module(extension.__name__ + ".io.block_table")
        blocks = importlib.import_module(extension.__name__ + ".format.generated.blocks")
        structs = importlib.import_module(extension.__name__ + ".format.generated.structs")
        with (profile / "rollback.nif").open("rb") as stream:
            table = reader.read_nif(stream)
        table.ctx.bs_version = table.header.bs_header.bs_version = 175
        table.header.bs_header.max_filepath = structs.ExportString(length=0, value=[])
        reference = structs.BSMesh(
            num_verts=4,
            indices_size=6,
            flags=0x80000000,
            mesh_path=structs.SizedString(length=6, value=list(b"sample")),
        )
        table.blocks = [
            blocks.BSGeometry(
                name=structs.string(index=0xFFFFFFFF),
                controller=-1,
                collision_object=-1,
                translation=structs.Vector3(7, 22, 34),
                rotation=structs.Matrix33(m12=-1, m21=1, m33=1),
                scale=2,
                bounding_sphere=structs.NiBound(center=structs.Vector3(), radius=200),
                bound_min_max=np.array([-200, -200, -200, 200, 200, 200], dtype=np.float32),
                skin=1,
                shader_property=-1,
                alpha_property=-1,
                num_extra_data_list=1,
                extra_data_list=[2],
                meshes=[
                    structs.BSMeshArray(has_mesh=1, mesh=reference),
                    structs.BSMeshArray(),
                    structs.BSMeshArray(has_mesh=1, mesh=reference),
                    structs.BSMeshArray(),
                ],
            ),
            blocks.BSSkinInstance(skeleton_root=-1, data=-1, num_bones=2, bones=[-1, -1]),
            blocks.SkinAttach(
                name=structs.string(index=0xFFFFFFFF),
                num_bones=2,
                bones=[
                    structs.SizedString(length=len(name), value=list(name))
                    for name in (b"Chest", b"Arm")
                ],
            ),
        ]
        table.footer = structs.Footer(num_roots=1, roots=[0])
        nif_path = root / "folder_source.nif"
        with nif_path.open("wb") as stream:
            reader.write_nif(stream, table)
        reload_checks["folder_import"] = _check_starfield_folder(
            root,
            extension,
            nif_path,
            expected_world=[[0, -2, 0, 7], [2, 0, 0, 22], [0, 0, 2, 34], [0, 0, 0, 1]],
        )
        reload_checks["cell_import"] = _check_starfield_cell(root, extension, nif_path)
        return reload_checks
    finally:
        prefs.starfield_data = previous_root
        created = set(bpy.data.user_map()) - previous_ids
        if created:
            bpy.data.batch_remove(ids=created)
        assert set(bpy.data.user_map()) == previous_ids


def _check_starfield_folder(
    profile: Path, extension: ModuleType, source: Path, *, expected_world=None
) -> list[dict]:
    import threading

    import bpy
    import numpy as np

    batch = importlib.import_module(extension.__name__ + ".ops.import_batch")
    snapshot_module = importlib.import_module(extension.__name__ + ".bridge.import_snapshot")
    prefs = extension.preferences.get_prefs()
    mesh_props = extension.mesh_props
    root = profile / (source.stem + "_folder_checks")
    root.mkdir()
    for name in ("a.nif", "b.nif"):
        (root / name).write_bytes(source.read_bytes())

    def signature(obj):
        return {
            "positions": [tuple(vertex.co) for vertex in obj.data.vertices],
            "triangles": [tuple(face.vertices) for face in obj.data.polygons],
            "uvs": [tuple(loop.uv) for loop in obj.data.uv_layers.active.data],
            "normals": [tuple(normal.vector) for normal in obj.data.corner_normals],
            "weights": [
                sorted((obj.vertex_groups[item.group].name, item.weight) for item in vertex.groups)
                for vertex in obj.data.vertices
            ],
            "groups": [group.name for group in obj.vertex_groups],
            "palette": obj.data.nifblend_shape.starfield_bone_names,
            "refs": mesh_props.read_fo76_slots_from_mesh(obj.data),
            "world": [tuple(row) for row in obj.matrix_world],
        }

    previous = set(bpy.data.user_map())
    snapshot = snapshot_module.ImportSnapshot(bpy, bpy.context)
    try:
        assert bpy.ops.nifblend.import_nif(filepath=str(source)) == {"FINISHED"}
        bpy.context.view_layer.update()
        single = [obj for obj in bpy.data.objects if obj not in previous and obj.type == "MESH"]
        expected = {obj.data.nifblend_shape.starfield_lod_index: signature(obj) for obj in single}
        assert expected and len(expected) == len(single)
        if expected_world is not None:
            for obj in single:
                np.testing.assert_allclose(obj.matrix_world, expected_world, atol=2e-5, rtol=0)
    finally:
        snapshot.rollback()
    assert set(bpy.data.user_map()) == previous
    results = []
    main_thread = threading.get_ident()
    original_prefs = batch.get_prefs

    def checked_prefs(context):
        assert threading.get_ident() == main_thread
        return original_prefs(context)

    for collections in (False, True):
        for fail_weights in (False, True):
            snapshot = snapshot_module.ImportSnapshot(bpy, bpy.context)
            original_skin = batch.apply_skin_to_object
            bad_calls = 0

            def skin_with_failure(
                skin, obj, original_skin=original_skin, fail_weights=fail_weights
            ):
                nonlocal bad_calls
                original_skin(skin, obj)
                if fail_weights and Path(obj.nifblend.source_path).name == "b.nif":
                    bad_calls += 1
                    if bad_calls == len(expected):
                        raise RuntimeError("injected folder weight failure")

            try:
                with (
                    patch.object(batch, "get_prefs", checked_prefs),
                    patch.object(batch, "apply_skin_to_object", skin_with_failure),
                ):
                    status = bpy.ops.nifblend.import_batch(
                        directory=str(root),
                        recursive=False,
                        max_workers=2,
                        collection_per_file=collections,
                    )
                assert status == {"FINISHED"}
                bpy.context.view_layer.update()
                created = set(bpy.data.user_map()) - previous
                objects = [item for item in created if isinstance(item, bpy.types.Object)]
                count = len(expected) * (1 if fail_weights else 2)
                assert len(objects) == count
                assert sum(isinstance(item, bpy.types.Mesh) for item in created) == count
                assert sum(isinstance(item, bpy.types.Collection) for item in created) == (
                    (1 if fail_weights else 2) if collections else 0
                )
                assert all(
                    isinstance(item, (bpy.types.Object, bpy.types.Mesh, bpy.types.Collection))
                    for item in created
                )
                for obj in objects:
                    wanted = expected[obj.data.nifblend_shape.starfield_lod_index]
                    assert signature(obj) == wanted
                    assert obj.nifblend.game_profile == "starfield"
                    assert (
                        obj.nifblend.nif_version,
                        obj.nifblend.user_version,
                        obj.nifblend.bs_version,
                    ) == (0x14020007, 12, 175)
                    assert obj.nifblend.block_origin == "BSGeometry"
                    if fail_weights:
                        assert Path(obj.nifblend.source_path).name == "a.nif"
                    assert all(face.use_smooth for face in obj.data.polygons)
                    bpy.ops.object.select_all(action="DESELECT")
                    obj.select_set(True)
                    bpy.context.view_layer.objects.active = obj
                    for _ in range(2):
                        assert bpy.ops.nifblend.starfield_reload_external_mesh() == {"FINISHED"}
                        assert signature(obj) == wanted
                results.append(
                    {
                        "collections": collections,
                        "weight_failure": fail_weights,
                        "meshes": count,
                        "lods": sorted(expected),
                        "reloads_per_mesh": 2,
                        "geometry_weights_metadata_world_exact": True,
                    }
                )
            finally:
                snapshot.rollback()
            assert set(bpy.data.user_map()) == previous
    saved_root = prefs.starfield_data
    try:
        prefs.starfield_data = ""
        assert bpy.ops.nifblend.import_batch(directory=str(root), recursive=False) == {"CANCELLED"}
        assert set(bpy.data.user_map()) == previous
    finally:
        prefs.starfield_data = saved_root
    return results


def _check_starfield_cell(profile: Path, extension: ModuleType, source: Path) -> list[dict]:
    import bpy
    import numpy as np

    cell = importlib.import_module(extension.__name__ + ".ops.import_cell")
    snapshot_module = importlib.import_module(extension.__name__ + ".bridge.import_snapshot")
    prefs = extension.preferences.get_prefs()
    root = profile / (source.stem + "_cell_checks")
    root.mkdir()
    copied_source = root / source.name
    copied_source.write_bytes(source.read_bytes())
    csv = root / "placements.csv"
    csv.write_text(
        "# model,x,y,z,rx,ry,rz,scale\n"
        f"{source.name},10,20,30,0,0,0,1\n"
        f"{source.name},40,50,60,0,0,90,2\n"
        f"{source.name},-20,-10,0,0,0,-90,0.5\n",
        encoding="utf-8",
    )
    placements = np.array(
        [
            [[1, 0, 0, 10], [0, 1, 0, 20], [0, 0, 1, 30], [0, 0, 0, 1]],
            [[0, 2, 0, 40], [-2, 0, 0, 50], [0, 0, 2, 60], [0, 0, 0, 1]],
            [[0, -0.5, 0, -20], [0.5, 0, 0, -10], [0, 0, 0.5, 0], [0, 0, 0, 1]],
        ],
        dtype=np.float64,
    )

    def signature(obj):
        return {
            "positions": [tuple(vertex.co) for vertex in obj.data.vertices],
            "triangles": [tuple(face.vertices) for face in obj.data.polygons],
            "normals": [tuple(normal.vector) for normal in obj.data.corner_normals],
            "uvs": [tuple(loop.uv) for loop in obj.data.uv_layers.active.data],
            "weights": [
                sorted((obj.vertex_groups[item.group].name, item.weight) for item in vertex.groups)
                for vertex in obj.data.vertices
            ],
            "groups": [group.name for group in obj.vertex_groups],
            "palette": obj.data.nifblend_shape.starfield_bone_names,
            "refs": extension.mesh_props.read_fo76_slots_from_mesh(obj.data),
        }

    previous = set(bpy.data.user_map())
    snapshot = snapshot_module.ImportSnapshot(bpy, bpy.context)
    try:
        assert bpy.ops.nifblend.import_nif(filepath=str(source)) == {"FINISHED"}
        bpy.context.view_layer.update()
        singles = [obj for obj in bpy.data.objects if obj not in previous and obj.type == "MESH"]
        expected = {
            obj.data.nifblend_shape.starfield_lod_index: (
                signature(obj),
                np.array(obj.matrix_world),
            )
            for obj in singles
        }
        assert expected and len(expected) == len(singles)
    finally:
        snapshot.rollback()
    results = []
    for instances in (False, True):
        for normalize in (False, True):
            snapshot = snapshot_module.ImportSnapshot(bpy, bpy.context)
            try:
                assert bpy.ops.nifblend.import_cell(
                    filepath=str(csv),
                    mesh_root=str(root),
                    worker_count=2,
                    exclude_prefixes="",
                    instance_duplicates=instances,
                    normalize_location=normalize,
                ) == {"FINISHED"}
                bpy.context.view_layer.update()
                created = set(bpy.data.user_map()) - previous
                collections = [item for item in created if isinstance(item, bpy.types.Collection)]
                assert len(collections) == 1
                objects = list(collections[0].objects)
                assert len(objects) == len(expected) * 3
                assert sum(isinstance(item, bpy.types.Object) for item in created) == len(objects)
                meshes = [item for item in created if isinstance(item, bpy.types.Mesh)]
                assert len(meshes) == len(expected) * (1 if instances else 3)
                assert all(mesh.users == (3 if instances else 1) for mesh in meshes)
                max_matrix_error = max_world_error = 0.0
                for lod, (wanted, source_world) in expected.items():
                    placed = [
                        obj for obj in objects if obj.data.nifblend_shape.starfield_lod_index == lod
                    ]
                    assert len(placed) == 3
                    remaining_worlds = []
                    for placement in placements:
                        placement = placement.copy()
                        if normalize:
                            placement[:3, 3] -= [10, 20, 30]
                        remaining_worlds.append(placement @ source_world)
                    for obj in placed:
                        assert signature(obj) == wanted
                        assert obj.nifblend.game_profile == "starfield"
                        assert obj.nifblend.source_path == str(copied_source)
                        assert obj.nifblend.block_origin == "BSGeometry"
                        assert (
                            obj.nifblend.nif_version,
                            obj.nifblend.user_version,
                            obj.nifblend.bs_version,
                        ) == (0x14020007, 12, 175)
                        actual = np.array(obj.matrix_world)
                        nearest = min(
                            range(len(remaining_worlds)),
                            key=lambda index: np.max(np.abs(actual - remaining_worlds[index])),
                        )
                        world = remaining_worlds.pop(nearest)
                        np.testing.assert_allclose(actual, world, atol=2e-4, rtol=0)
                        matrix_error = float(np.max(np.abs(actual - world)))
                        local = np.array(wanted["positions"])
                        actual_vertices = np.array(
                            [tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]
                        )
                        wanted_vertices = local @ world[:3, :3].T + world[:3, 3]
                        delta = np.abs(actual - world)
                        allowance = np.abs(local) @ delta[:3, :3].T + delta[:3, 3]
                        allowance += (
                            8
                            * np.finfo(np.float32).eps
                            * (np.abs(local) @ np.abs(actual[:3, :3]).T + np.abs(actual[:3, 3]))
                            + 1e-6
                        )
                        assert np.all(np.abs(actual_vertices - wanted_vertices) <= allowance)
                        max_matrix_error = max(max_matrix_error, matrix_error)
                        max_world_error = max(
                            max_world_error,
                            float(np.max(np.abs(actual_vertices - wanted_vertices))),
                        )
                        assert all(face.use_smooth for face in obj.data.polygons)
                    target, *siblings = placed
                    sibling_data = [obj.data for obj in siblings]
                    target_world = target.matrix_world.copy()
                    bpy.ops.object.select_all(action="DESELECT")
                    target.select_set(True)
                    bpy.context.view_layer.objects.active = target
                    for _ in range(2):
                        assert bpy.ops.nifblend.starfield_reload_external_mesh() == {"FINISHED"}
                        assert signature(target) == wanted
                        np.testing.assert_array_equal(target.matrix_world, target_world)
                        for sibling, data in zip(siblings, sibling_data, strict=True):
                            assert sibling.data == data and signature(sibling) == wanted
                results.append(
                    {
                        "instances": instances,
                        "normalize": normalize,
                        "objects": len(objects),
                        "meshes_before_reload": len(meshes),
                        "lods": sorted(expected),
                        "matrix_max_error": max_matrix_error,
                        "world_vertex_max_error": max_world_error,
                        "geometry_weights_metadata_exact": True,
                        "reloads_per_lod": 2,
                    }
                )
            finally:
                snapshot.rollback()
            assert set(bpy.data.user_map()) == previous
        for stage in ("skin", "placement"):
            selected = set(bpy.context.selected_objects)
            active = bpy.context.view_layer.objects.active
            calls = 0
            owner = cell if stage == "skin" else cell.math
            name = "apply_skin_to_object" if stage == "skin" else "remainder"
            original = getattr(owner, name)

            def fail(*args, original=original, stage=stage, **kwargs):
                nonlocal calls
                value = original(*args, **kwargs)
                calls += 1
                if calls == (1 if stage == "skin" else 7):
                    raise RuntimeError("injected Starfield cell failure")
                return value

            with patch.object(owner, name, side_effect=fail):
                try:
                    status = bpy.ops.nifblend.import_cell(
                        filepath=str(csv),
                        mesh_root=str(root),
                        exclude_prefixes="",
                        instance_duplicates=instances,
                        normalize_location=False,
                    )
                except RuntimeError as exc:
                    assert "injected Starfield cell failure" in str(exc)
                else:
                    assert status == {"CANCELLED"}
            assert set(bpy.data.user_map()) == previous
            assert set(bpy.context.selected_objects) == selected
            assert bpy.context.view_layer.objects.active == active
            results.append(
                {"instances": instances, "rollback": stage, "ids_selection_preserved": True}
            )
    saved_root = prefs.starfield_data
    try:
        prefs.starfield_data = ""
        assert bpy.ops.nifblend.import_cell(
            filepath=str(csv), mesh_root=str(root), exclude_prefixes=""
        ) == {"CANCELLED"}
        assert set(bpy.data.user_map()) == previous
    finally:
        prefs.starfield_data = saved_root
    return results


def _check_material_flag_values(extension: ModuleType, records: list[tuple[str, int, int]]) -> None:
    import bpy

    material_out = importlib.import_module(extension.__name__ + ".bridge.material_out")
    base = importlib.import_module(extension.__name__ + ".format.base")
    context = base.ReadContext(version=0x14020007, user_version=12, bs_version=100)
    for name, flags_1, flags_2 in records:
        material = bpy.data.materials[name]
        for field_name, value in (("shader_flags_1", flags_1), ("shader_flags_2", flags_2)):
            expected_storage = value if value < 0x80000000 else value - 0x100000000
            assert getattr(material.nifblend, field_name) == expected_storage
        data = material_out.material_data_from_blender(material)
        assert (data.shader_flags_1, data.shader_flags_2) == (flags_1, flags_2)
        shader = material_out.material_data_to_bslighting(data)
        stream = io.BytesIO()
        shader.write(stream, context)
        stream.seek(0)
        decoded = type(shader).read(stream, context)
        assert (decoded.shader_flags_1, decoded.shader_flags_2) == (flags_1, flags_2)
        assert stream.read() == b""


def _check_static_mesh_layout(profile: Path, extension: ModuleType) -> list[dict]:
    import bpy

    header_api = importlib.import_module(extension.__name__ + ".io.header")
    positions = [(70000.25, -2.125, 3), (70001.25, -2.125, 3), (70000.25, -1.125, 3)]
    blender_uvs = [(0.25, 0.25), (0.75, 0.25), (0.25, 0.75)]
    colors = [(1, 0, 0, 1), (0, 1, 0, 1), (0, 0, 1, 1)]
    mesh = bpy.data.meshes.new("StaticLayout")
    mesh.from_pydata(positions, [], [(0, 1, 2)])
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uv_layer.data.foreach_set("uv", [component for uv in blender_uvs for component in uv])
    color_layer = mesh.color_attributes.new(name="Color", type="FLOAT_COLOR", domain="POINT")
    color_layer.data.foreach_set("color", [component for color in colors for component in color])
    mesh.update()
    bpy.ops.object.select_all(action="DESELECT")
    mesh_object = bpy.data.objects.new("StaticLayout", mesh)
    bpy.context.collection.objects.link(mesh_object)
    mesh_object.select_set(True)
    bpy.context.view_layer.objects.active = mesh_object

    expected_vertices = b"".join(
        struct.pack(
            "<3fI2e8B",
            *position,
            0,
            uv[0],
            1 - uv[1],
            128,
            128,
            255,
            128,
            *(component * 255 for component in color),
        )
        for position, uv, color in zip(positions, blender_uvs, colors, strict=True)
    )
    expected_payload = expected_vertices + struct.pack("<3H", 0, 1, 2)
    expected_descriptor = (0x42B << 44) | (6 << 24) | (5 << 16) | (4 << 8) | 7
    expected_tail = (
        struct.pack("<QHHI", expected_descriptor, 1, 3, len(expected_payload))
        + expected_payload
        + bytes(4)
    )
    single_path = profile / "static_layout.nif"
    batch_dir = profile / "static_layout_batch"
    assert bpy.ops.nifblend.export_nif(filepath=str(single_path)) == {"FINISHED"}
    assert bpy.ops.nifblend.export_batch(directory=str(batch_dir), overwrite=True) == {"FINISHED"}
    results = []
    for label, path in (("NIF", single_path), ("batch", batch_dir / "StaticLayout.nif")):
        with path.open("rb") as stream:
            header, context = header_api.read_nif_header(stream)
            assert context.bs_version == 100
            assert header.num_blocks == 1
            assert bytes(header.block_types[0].value) == b"BSTriShape"
            body = stream.read()
        assert body[-8:] == struct.pack("<II", 1, 0)
        block_bytes = body[:-8]
        assert block_bytes[-len(expected_tail) :] == expected_tail
        results.append(
            {
                "operator": label,
                "vertices": 3,
                "triangles": 1,
                "stride_bytes": 28,
                "data_size": len(expected_payload),
                "raw_bytes_match": True,
            }
        )
    return results


def _check_skinned_mesh_layout(profile: Path, extension: ModuleType) -> list[dict]:
    import bpy
    import numpy as np

    block_table = importlib.import_module(extension.__name__ + ".io.block_table")
    header_api = importlib.import_module(extension.__name__ + ".io.header")
    blocks_api = importlib.import_module(extension.__name__ + ".format.generated.blocks")
    bpy.ops.object.select_all(action="DESELECT")
    rig = bpy.data.objects.new("SkinLayoutRig", bpy.data.armatures.new("SkinLayoutRig"))
    bpy.context.collection.objects.link(rig)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bone = rig.data.edit_bones.new("Root")
    bone.head = (0, 0, 0)
    bone.tail = (0, 1, 0)
    bpy.ops.object.mode_set(mode="OBJECT")
    positions = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
    mesh = bpy.data.meshes.new("SkinLayout")
    mesh.from_pydata(positions, [], [(0, 1, 2)])
    mesh.update()
    mesh_object = bpy.data.objects.new("SkinLayout", mesh)
    bpy.context.collection.objects.link(mesh_object)
    mesh_object.parent = rig
    modifier = mesh_object.modifiers.new(name="Armature", type="ARMATURE")
    modifier.object = rig
    mesh_object.vertex_groups.new(name="Root").add([0, 1, 2], 1, "REPLACE")
    rig.select_set(False)
    mesh_object.select_set(True)
    bpy.context.view_layer.objects.active = mesh_object
    single_path = profile / "skin_layout.nif"
    batch_dir = profile / "skin_layout_batch"
    assert bpy.ops.nifblend.export_nif(filepath=str(single_path)) == {"FINISHED"}
    assert bpy.ops.nifblend.export_batch(directory=str(batch_dir), overwrite=True) == {"FINISHED"}

    descriptor = (0x449 << 44) | (5 << 28) | (4 << 16) | 8
    vertex_bytes = b"".join(
        struct.pack("<3fI4B4e4B", *position, 0, 128, 128, 255, 128, 1, 0, 0, 0, 0, 0, 0, 0)
        for position in positions
    )
    expected_partition = (
        struct.pack("<IIIQ", 1, 96, 32, descriptor)
        + vertex_bytes
        + struct.pack("<6H", 3, 1, 1, 0, 4, 0)
        + b"\x01"
        + struct.pack("<3H", 0, 1, 2)
        + b"\x01"
        + struct.pack("<12f", 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0)
        + b"\x01"
        + struct.pack("<3H", 0, 1, 2)
        + b"\x01"
        + bytes(12)
        + b"\x00\x00"
        + struct.pack("<Q3H", descriptor, 0, 1, 2)
    )
    expected_shape_tail = struct.pack("<QHHII", descriptor, 0, 0, 0, 0)

    def evaluated_positions(target, armature, offset):
        armature.pose.bones["Root"].location = offset
        bpy.context.view_layer.update()
        evaluated = target.evaluated_get(bpy.context.evaluated_depsgraph_get())
        evaluated_mesh = evaluated.to_mesh()
        try:
            return np.array([tuple(vertex.co) for vertex in evaluated_mesh.vertices])
        finally:
            evaluated.to_mesh_clear()

    results = []
    for label, path in (("NIF", single_path), ("batch", batch_dir / "SkinLayout.nif")):
        with path.open("rb") as stream:
            header, context = header_api.read_nif_header(stream)
            assert context.bs_version == 100
            payloads = [stream.read(int(size)) for size in header.block_size]
        with path.open("rb") as stream:
            table = block_table.read_nif(stream)
        shape_index = next(
            index
            for index, block in enumerate(table.blocks)
            if isinstance(block, blocks_api.BSTriShape)
        )
        shape = table.blocks[shape_index]
        instance = table.blocks[shape.skin]
        partition = table.blocks[instance.skin_partition]
        assert isinstance(partition, blocks_api.NiSkinPartition)
        assert payloads[instance.skin_partition] == expected_partition
        assert payloads[shape_index][-len(expected_shape_tail) :] == expected_shape_tail
        assert shape.vertex_data == shape.triangles == []
        assert shape.num_vertices == shape.num_triangles == shape.data_size == 0
        previous_objects = set(bpy.data.objects)
        assert bpy.ops.nifblend.import_nif(filepath=str(path)) == {"FINISHED"}
        imported = [
            obj for obj in bpy.data.objects if obj not in previous_objects and obj.type == "MESH"
        ]
        assert len(imported) == 1
        restored = imported[0]
        np.testing.assert_array_equal(
            [tuple(vertex.co) for vertex in restored.data.vertices], positions
        )
        assert [tuple(face.vertices) for face in restored.data.polygons] == [(0, 1, 2)]
        assert restored.parent.type == "ARMATURE"
        assert any(
            mod.type == "ARMATURE" and mod.object == restored.parent for mod in restored.modifiers
        )
        assert [restored.vertex_groups["Root"].weight(index) for index in range(3)] == [1, 1, 1]
        max_error = 0.0
        for offset in ((0, 0, 0), (0.25, 0.5, 0.75)):
            expected = evaluated_positions(mesh_object, rig, offset)
            actual = evaluated_positions(restored, restored.parent, offset)
            np.testing.assert_allclose(expected, np.array(positions) + offset, atol=1e-6)
            np.testing.assert_allclose(actual, expected, atol=1e-6)
            max_error = max(max_error, float(np.abs(actual - expected).max()))
        results.append(
            {
                "operator": label,
                "vertices": 3,
                "triangles": 1,
                "partitions": 1,
                "stride_bytes": 32,
                "data_size": 96,
                "raw_bytes_match": True,
                "geometry_and_weights_restored": True,
                "max_deformation_error": max_error,
            }
        )
    return results


def _check_skin_bind_transforms(profile: Path, extension: ModuleType) -> list[dict]:
    import itertools
    from dataclasses import fields

    import bpy
    import numpy as np
    from mathutils import Euler, Matrix

    block_table = importlib.import_module(extension.__name__ + ".io.block_table")
    armature_in = importlib.import_module(extension.__name__ + ".bridge.armature_in")
    blocks_api = importlib.import_module(extension.__name__ + ".format.generated.blocks")
    header_api = importlib.import_module(extension.__name__ + ".io.header")
    bpy.ops.object.select_all(action="DESELECT")
    rig = bpy.data.objects.new("BindRig", bpy.data.armatures.new("BindRig"))
    bpy.context.collection.objects.link(rig)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    root = rig.data.edit_bones.new("BindRoot")
    root.head = (1, -2, 0.5)
    root.tail = (1, -1, 0.5)
    root.roll = 0.37
    child = rig.data.edit_bones.new("BindChild")
    child.parent = root
    child.head = (1, -1, 0.5)
    child.tail = (2, 0, 1.5)
    child.roll = -0.41
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.location = (3, -2, 4)
    rig.rotation_euler = (0.2, -0.3, 0.4)
    bone_names = [bone.name for bone in rig.data.bones]
    positions = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    weights = [(1, 0), (0.25, 0.75), (0, 1), (0.5, 0.5)]
    mesh = bpy.data.meshes.new("BindMesh")
    mesh.from_pydata(positions, [], [(0, 1, 2), (0, 2, 3)])
    mesh.update()
    mesh_object = bpy.data.objects.new("BindMesh", mesh)
    bpy.context.collection.objects.link(mesh_object)
    mesh_object.parent = rig
    mesh_object.matrix_world = (
        Matrix.Translation((-2, 4, 1))
        @ Euler((0.3, 0.2, -0.1)).to_matrix().to_4x4()
        @ Matrix.Scale(1.5, 4)
    )
    modifier = mesh_object.modifiers.new(name="Armature", type="ARMATURE")
    modifier.object = rig
    for bone_index, name in enumerate(bone_names):
        group = mesh_object.vertex_groups.new(name=name)
        for vertex_index, vertex_weights in enumerate(weights):
            if vertex_weights[bone_index]:
                group.add([vertex_index], vertex_weights[bone_index], "REPLACE")
    rig.select_set(False)
    mesh_object.select_set(True)
    bpy.context.view_layer.objects.active = mesh_object
    bpy.context.view_layer.update()
    mesh_world = np.array(mesh_object.matrix_world, dtype=np.float64)
    bone_worlds = [np.array(rig.matrix_world @ bone.matrix_local) for bone in rig.data.bones]
    single_path = profile / "skin_bind.nif"
    batch_dir = profile / "skin_bind_batch"
    assert bpy.ops.nifblend.export_nif(filepath=str(single_path)) == {"FINISHED"}
    assert bpy.ops.nifblend.export_batch(directory=str(batch_dir), overwrite=True) == {"FINISHED"}

    with single_path.open("rb") as stream:
        fade_table = block_table.read_nif(stream)
    fade_table.blocks = [
        blocks_api.BSFadeNode(**{field.name: getattr(block, field.name) for field in fields(block)})
        if isinstance(block, blocks_api.NiNode)
        else block
        for block in fade_table.blocks
    ]
    assert sum(isinstance(block, blocks_api.BSFadeNode) for block in fade_table.blocks) == 2
    fade_path = profile / "fade_node_bind.nif"
    with fade_path.open("wb") as stream:
        block_table.write_nif(stream, fade_table)

    def pose(target, factor):
        pose_root = target.pose.bones["BindRoot"]
        pose_root.rotation_mode = "XYZ"
        pose_root.rotation_euler = (0.2 * factor, -0.1 * factor, 0.3 * factor)
        pose_root.location = (0.15 * factor, -0.2 * factor, 0.1 * factor)
        pose_child = target.pose.bones["BindChild"]
        pose_child.rotation_mode = "XYZ"
        pose_child.rotation_euler = (-0.3 * factor, 0.4 * factor, 0.1 * factor)
        pose_child.location = (-0.1 * factor, 0.15 * factor, 0.2 * factor)
        bpy.context.view_layer.update()

    def evaluated_world_vertices(target):
        evaluated = target.evaluated_get(bpy.context.evaluated_depsgraph_get())
        evaluated_mesh = evaluated.to_mesh()
        try:
            return np.array(
                [tuple(evaluated.matrix_world @ vertex.co) for vertex in evaluated_mesh.vertices]
            )
        finally:
            evaluated.to_mesh_clear()

    results = []
    for label, path in (
        ("NIF", single_path),
        ("batch", batch_dir / "BindMesh.nif"),
        ("BSFadeNode import", fade_path),
    ):
        with path.open("rb") as stream:
            table = block_table.read_nif(stream)
        if label == "BSFadeNode import":
            assert sum(isinstance(block, blocks_api.BSFadeNode) for block in table.blocks) == 2
        shape = table.blocks[-1]
        instance = table.blocks[shape.skin]
        skin = table.blocks[instance.data]
        partition = table.blocks[instance.skin_partition]
        world = armature_in.compute_world_transforms(table)
        np.testing.assert_allclose(world[len(table.blocks) - 1], mesh_world, atol=2e-5)
        global_to_skin = armature_in.node_local_matrix(skin.skin_transform)
        np.testing.assert_allclose(global_to_skin, np.linalg.inv(mesh_world), atol=2e-5)
        skin_to_bones = [
            armature_in.node_local_matrix(bone.skin_transform) for bone in skin.bone_list
        ]
        with path.open("rb") as stream:
            header, _context = header_api.read_nif_header(stream)
            stream.read(sum(header.block_size[: instance.data]))
            skin_bytes = stream.read(header.block_size[instance.data])
        assert struct.unpack_from("<IB", skin_bytes, 52) == (len(bone_names), 1)
        cursor = 57
        bounds = []
        for bone_index, bone in enumerate(skin.bone_list):
            coefficients = np.array(struct.unpack_from("<13f", skin_bytes, cursor))
            bound = np.array(struct.unpack_from("<4f", skin_bytes, cursor + 52))
            vertex_count = struct.unpack_from("<H", skin_bytes, cursor + 68)[0]
            cursor += 70
            raw_weights = [
                struct.unpack_from("<Hf", skin_bytes, cursor + 6 * entry)
                for entry in range(vertex_count)
            ]
            cursor += 6 * vertex_count
            indices = [index for index, value in enumerate(weights) if value[bone_index] > 0]
            assert raw_weights == [(index, weights[index][bone_index]) for index in indices]
            influenced = np.array(positions)[indices]
            bone_positions = (
                influenced @ coefficients[:9].reshape((3, 3)).T * coefficients[12]
                + coefficients[9:12]
            )
            lower, upper = bone_positions.min(axis=0), bone_positions.max(axis=0)
            corners = np.array(list(itertools.product(*zip(lower, upper, strict=True))))
            assert np.isfinite(bound).all() and bound[3] > 0
            np.testing.assert_allclose(bound[:3], (lower + upper) / 2, atol=1e-6)
            assert np.all(np.linalg.norm(corners - bound[:3], axis=1) <= bound[3])
            stored = bone.bounding_sphere
            np.testing.assert_array_equal(
                bound, [stored.center.x, stored.center.y, stored.center.z, stored.radius]
            )
            bounds.append(bound)
        assert cursor == len(skin_bytes)
        for bone_ref, expected, inverse_bind in zip(
            instance.bones, bone_worlds, skin_to_bones, strict=True
        ):
            np.testing.assert_allclose(world[bone_ref], expected, atol=2e-5)
            np.testing.assert_allclose(
                global_to_skin @ expected @ inverse_bind, np.eye(4), atol=2e-5
            )
        pose(rig, 0)
        previous_objects = set(bpy.data.objects)
        assert bpy.ops.nifblend.import_nif(filepath=str(path)) == {"FINISHED"}
        restored = next(
            obj for obj in bpy.data.objects if obj not in previous_objects and obj.type == "MESH"
        )
        np.testing.assert_allclose(restored.matrix_world, mesh_world, atol=2e-5)
        for name, expected in zip(bone_names, bone_worlds, strict=True):
            np.testing.assert_allclose(
                restored.parent.matrix_world @ restored.parent.data.bones[name].matrix_local,
                expected,
                atol=2e-5,
            )
        max_export_error = max_reimport_error = 0.0
        for factor in (0, 0.5, 1):
            pose(rig, factor)
            expected = evaluated_world_vertices(mesh_object)
            posed_worlds = [
                np.array(rig.matrix_world @ rig.pose.bones[name].matrix) for name in bone_names
            ]
            for bone_index, bound in enumerate(bounds):
                indices = [index for index, value in enumerate(weights) if value[bone_index] > 0]
                original_bind = np.linalg.solve(bone_worlds[bone_index], mesh_world)
                original_bone_positions = (
                    np.array(positions)[indices] @ original_bind[:3, :3].T + original_bind[:3, 3]
                )
                posed_world = posed_worlds[bone_index]
                contributions = original_bone_positions @ posed_world[:3, :3].T + posed_world[:3, 3]
                center = posed_world[:3, :3] @ bound[:3] + posed_world[:3, 3]
                radius = bound[3] * np.linalg.norm(posed_world[:3, 0])
                assert np.all(np.linalg.norm(contributions - center, axis=1) <= radius + 3e-5)
            decoded = []
            for vertex in partition.vertex_data:
                position = np.array([vertex.vertex.x, vertex.vertex.y, vertex.vertex.z, 1])
                blended = np.zeros(4)
                for bone_index, weight in zip(
                    vertex.bone_indices, vertex.bone_weights, strict=True
                ):
                    blended += weight * (
                        posed_worlds[bone_index] @ skin_to_bones[bone_index] @ position
                    )
                decoded.append(blended[:3])
            np.testing.assert_allclose(decoded, expected, atol=3e-5)
            max_export_error = max(
                max_export_error, float(np.abs(np.array(decoded) - expected).max())
            )
            pose(restored.parent, factor)
            actual = evaluated_world_vertices(restored)
            np.testing.assert_allclose(actual, expected, atol=3e-5)
            max_reimport_error = max(max_reimport_error, float(np.abs(actual - expected).max()))
        results.append(
            {
                "operator": label,
                "bones": 2,
                "pose_samples": 3,
                "raw_bone_bounds_match": True,
                "posed_bone_bounds_enclose": True,
                "max_serialized_skin_error": max_export_error,
                "max_reimport_error": max_reimport_error,
            }
        )
    return results


def _check_animation_round_trip(profile: Path, extension: ModuleType) -> list[dict]:
    import bpy
    import numpy as np
    from mathutils import Quaternion

    curves_api = importlib.import_module(extension.__name__ + ".bridge.action_curves")
    animation_in = importlib.import_module(extension.__name__ + ".bridge.animation_in")
    animation_out = importlib.import_module(extension.__name__ + ".bridge.animation_out")
    block_table = importlib.import_module(extension.__name__ + ".io.block_table")
    props = extension.animation_props
    results = []
    for mode in ("QUATERNION", "EULER"):
        bpy.ops.object.select_all(action="DESELECT")
        rig = bpy.data.objects.new(f"RoundTrip{mode}", bpy.data.armatures.new(f"Rig{mode}"))
        bpy.context.collection.objects.link(rig)
        rig.select_set(True)
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        edit_bone = rig.data.edit_bones.new("Root")
        edit_bone.head = (0, 0, 0)
        edit_bone.tail = (0, 1, 0)
        bpy.ops.object.mode_set(mode="OBJECT")
        bone = rig.pose.bones["Root"]
        bone.rotation_mode = "QUATERNION" if mode == "QUATERNION" else "XYZ"
        rotation_path = "rotation_quaternion" if mode == "QUATERNION" else "rotation_euler"
        for frame, factor in ((1, 0.0), (31, 1.0)):
            bone.location = (factor, 2 * factor, 3 * factor)
            bone.scale = (1 + 0.25 * factor,) * 3
            if mode == "QUATERNION":
                bone.rotation_quaternion = Quaternion((0, 0, 1), 0.8 * factor)
            else:
                bone.rotation_euler = (0.1 * factor, 0.2 * factor, 0.8 * factor)
            for data_path in ("location", rotation_path, "scale"):
                assert bone.keyframe_insert(data_path=data_path, frame=frame, group="Root")

        action = rig.animation_data.action
        action.name = f"Native{mode}"
        action.use_fake_user = True
        source_slot = rig.animation_data.action_slot
        curves = curves_api.action_fcurves(action, owner=rig)
        for curve in curves:
            for point in curve.keyframe_points:
                point.interpolation = "CONSTANT" if curve.data_path.endswith(".scale") else "LINEAR"
            curve.update()

        decoy_slot = action.slots.new(id_type="OBJECT", name="Unrelated")
        bag = action.layers[0].strips[0].channelbag(decoy_slot, ensure=True)
        decoy = bag.fcurves.new(data_path='pose.bones["Root"].location', index=0, group_name="Root")
        decoy.keyframe_points.add(2)
        decoy.keyframe_points.foreach_set("co", [121, 90, 151, 100])
        decoy.update()
        assert rig.animation_data.action_slot == source_slot
        props.apply_sequence_metadata_to_action(
            action, weight=0.75, frequency=1.25, accum_root_name="Root", accum_flags=0x1234
        )
        props.apply_text_keys_to_action(action, [(1 / 30, "start"), (31 / 30, "end")])
        props.apply_controlled_block_to_pose_bone(
            bone, priority=32, controller_type="NiTransformController", controller_id="root"
        )

        def sample_pose(target):
            samples = []
            for frame in (1, 16, 31):
                bpy.context.scene.frame_set(frame)
                samples.append(np.array(target.pose.bones["Root"].matrix_basis, dtype=np.float32))
            return np.stack(samples)

        expected_poses = sample_pose(rig)
        model = animation_out.animation_data_from_blender(
            action, owner=rig, pose_bones=rig.pose.bones
        )
        assert len(model.tracks) == 1
        np.testing.assert_allclose(
            [model.start_time, model.stop_time], [1 / 30, 31 / 30], atol=1e-6
        )
        path = profile / f"animation_{mode}.kf"
        assert bpy.ops.nifblend.export_kf(
            filepath=str(path), target_armature=rig.name, version_preset="SKYRIM_SE", fps=30
        ) == {"FINISHED"}
        with path.open("rb") as stream:
            table = block_table.read_nif(stream)
        decoded = animation_in.controller_sequence_to_animation_data(
            table, int(table.footer.roots[0])
        )
        assert len(decoded.tracks) == 1
        np.testing.assert_allclose(
            decoded.tracks[0].translation, model.tracks[0].translation, atol=1e-5
        )
        assert bpy.ops.nifblend.import_kf(
            filepath=str(path), target_armature=rig.name, rotation_mode=mode
        ) == {"FINISHED"}
        imported = rig.animation_data.action
        assert imported != action
        assert rig.animation_data.action_slot == imported.slots[0]
        restored_curves = curves_api.action_fcurves(imported, owner=rig)
        assert len(restored_curves) == (10 if mode == "QUATERNION" else 9)
        assert all(curve.group.name == "Root" for curve in restored_curves)
        assert all(len(curve.keyframe_points) == 2 for curve in restored_curves)
        for curve in restored_curves:
            expected_interpolation = "CONSTANT" if curve.data_path.endswith(".scale") else "LINEAR"
            assert all(
                point.interpolation == expected_interpolation for point in curve.keyframe_points
            )
        actual_poses = sample_pose(rig)
        np.testing.assert_allclose(actual_poses, expected_poses, atol=1e-5, rtol=1e-5)
        metadata = props.read_sequence_metadata_from_action(imported)
        assert metadata["weight"] == 0.75 and metadata["frequency"] == 1.25
        assert metadata["accum_root_name"] == "Root"
        assert metadata["accum_flags"] == 0
        text_keys = props.read_text_keys_from_action(imported)
        assert [text for _, text in text_keys] == ["start", "end"]
        np.testing.assert_allclose([time for time, _ in text_keys], [1 / 30, 31 / 30], atol=1e-6)
        bone_metadata = props.read_controlled_block_from_pose_bone(rig.pose.bones["Root"])
        assert bone_metadata["priority"] == 32 and bone_metadata["controller_id"] == "root"
        assert len(action.slots) == 2
        assert len(curves_api.action_fcurves(action, slot=decoy_slot)) == 1
        results.append(
            {
                "mode": mode,
                "curves": len(restored_curves),
                "tracks": len(decoded.tracks),
                "max_pose_error": float(np.abs(actual_poses - expected_poses).max()),
                "metadata": True,
                "decoy_slot_excluded": True,
            }
        )
    return results


def _check_import_failure_rollback(profile: Path, extension: ModuleType) -> list[str]:
    import bpy

    module = extension.import_nif
    material_api = importlib.import_module(extension.__name__ + ".bridge.material_in")
    armature_api = importlib.import_module(extension.__name__ + ".bridge.armature_in")
    base = importlib.import_module(extension.__name__ + ".format.base")
    blocks = importlib.import_module(extension.__name__ + ".format.generated.blocks")
    bpy.ops.object.select_all(action="DESELECT")
    existing_image = bpy.data.images.new("RollbackExistingNormal", width=1, height=1)
    existing_image.colorspace_settings.name = "sRGB"
    existing_image.pixels[:] = (0.25, 0.5, 0.75, 1)
    existing_material = bpy.data.materials.new("RollbackExistingMaterial")
    existing_material.use_nodes = True
    existing_material.node_tree.nodes.new("ShaderNodeTexImage").image = existing_image
    source_objects = []
    for index in range(2):
        mesh = bpy.data.meshes.new(f"RollbackSource{index}")
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        mesh.materials.append(existing_material)
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.context.collection.objects.link(obj)
        obj.select_set(True)
        source_objects.append(obj)
    bpy.context.view_layer.objects.active = source_objects[-1]
    source = profile / "rollback.nif"
    assert bpy.ops.nifblend.export_nif(filepath=str(source)) == {"FINISHED"}
    orphan_mesh = bpy.data.meshes.new("RollbackPreexistingOrphan")
    fake_material = bpy.data.materials.new("RollbackPreexistingFakeUser")
    fake_material.use_fake_user = True
    assert orphan_mesh.users == 0

    def snapshot():
        return {
            "ids": {
                kind: {
                    item.as_pointer(): (item.name, item.users, item.use_fake_user)
                    for item in getattr(bpy.data, kind)
                }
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
            },
            "links": {
                collection.as_pointer(): (
                    {obj.as_pointer() for obj in collection.objects},
                    {child.as_pointer() for child in collection.children},
                )
                for collection in [bpy.context.scene.collection, *bpy.data.collections]
            },
            "selected": {obj.as_pointer() for obj in bpy.context.selected_objects},
            "active": bpy.context.view_layer.objects.active.as_pointer(),
            "mode": bpy.context.mode,
            "color_space": existing_image.colorspace_settings.name,
            "pixels": tuple(existing_image.pixels),
        }

    def invoke_failure(expected):
        try:
            status = bpy.ops.nifblend.import_nif(filepath=str(source))
        except RuntimeError as error:
            assert expected in str(error), str(error)
            assert "cleanup failed" not in str(error), str(error)
        else:
            assert status == {"CANCELLED"}, status

    completed = []
    decode = module.import_bstrishape
    for phase in ("second_mesh", "material", "armature_edit"):
        before = snapshot()
        decode_calls = 0
        allocation_observed = []

        def fail_decode(shape, table, *, observed=allocation_observed):
            nonlocal decode_calls
            mesh = decode(shape, table)
            decode_calls += 1
            if decode_calls == 2:
                observed.append(mesh.as_pointer())
                raise ValueError("injected import rollback failure")
            return mesh

        def fail_attachment(*args, phase=phase, observed=allocation_observed, **kwargs):
            material = material_api.material_data_to_blender(
                material_api.MaterialData(
                    name="RollbackPartialMaterial", textures={"normal": existing_image.name}
                ),
                bpy=bpy,
            )
            assert existing_image.colorspace_settings.name == "sRGB"
            normal_image = next(
                node.image for node in material.node_tree.nodes if node.type == "TEX_IMAGE"
            )
            assert normal_image is not existing_image
            assert normal_image.colorspace_settings.name == "Non-Color"
            assert tuple(normal_image.pixels) == tuple(existing_image.pixels)
            group = bpy.data.node_groups.new("RollbackPartialGroup", "ShaderNodeTree")
            material.node_tree.nodes.new("ShaderNodeGroup").node_tree = group
            bpy.data.images.new("RollbackPartialImage", width=1, height=1).use_fake_user = True
            collection = bpy.data.collections.new("RollbackPartialCollection")
            bpy.context.collection.children.link(collection)
            observed.append(material.as_pointer())
            bpy.ops.object.select_all(action="DESELECT")
            if phase == "armature_edit":
                enter_edit = armature_api._enter_edit_mode

                def fail_in_edit(blender, context):
                    enter_edit(blender, context)
                    assert bpy.context.mode == "EDIT_ARMATURE"
                    raise ValueError("injected import rollback failure")

                with patch.object(armature_api, "_enter_edit_mode", fail_in_edit):
                    armature_api.armature_data_to_blender(
                        SimpleNamespace(name="RollbackPartialRig", bones=[]),
                        bpy=bpy,
                        context=bpy.context,
                    )
            raise ValueError("injected import rollback failure")

        attribute, failure = (
            ("import_bstrishape", fail_decode)
            if phase == "second_mesh"
            else ("_apply_shape_material_and_skin", fail_attachment)
        )
        with patch.object(module, attribute, failure):
            invoke_failure("injected import rollback failure")
        assert allocation_observed, phase
        after = snapshot()
        assert after == before, {
            "phase": phase,
            "changes": {
                key: (before[key], after[key]) for key in before if before[key] != after[key]
            },
        }
        completed.append(phase)

    starfield_table = SimpleNamespace(
        ctx=base.ReadContext(version=0x14020007, user_version=12, bs_version=172),
        blocks=[blocks.BSGeometry()],
        footer=SimpleNamespace(roots=[]),
    )
    before = snapshot()
    with (
        patch.object(module, "read_nif", return_value=starfield_table),
        patch.object(module, "data_root_for", return_value=str(profile)),
        patch.object(
            module,
            "bsgeometry_mesh_refs",
            return_value=[SimpleNamespace(has_mesh=True, mesh_path="missing.mesh")],
        ),
        patch.object(
            module, "walk_bsgeometry_external", return_value=([], ["injected LOD failure"])
        ),
        patch.object(module, "find_starfield_material_path", return_value=""),
        patch.object(module, "load_bsgeometry_material", return_value=(None, None)),
    ):
        assert bpy.ops.nifblend.import_nif(filepath=str(source)) == {"CANCELLED"}
    assert snapshot() == before
    completed.append("empty_starfield")

    bpy.ops.object.mode_set(mode="EDIT")
    before = snapshot()
    invoke_failure("Object Mode")
    assert snapshot() == before
    bpy.ops.object.mode_set(mode="OBJECT")
    completed.append("edit_mode_rejected")
    return completed


def _check_batch_cell_import_rollback(profile: Path, extension: ModuleType) -> list[str]:
    import bpy

    batch = extension.import_batch
    cell = extension.import_cell
    root = profile / "batch_cell_safety"
    root.mkdir()
    source_bytes = (profile / "rollback.nif").read_bytes()
    for stem in ("a_good", "b_bad", "c_later"):
        (root / f"{stem}.nif").write_bytes(source_bytes)
    csv_path = profile / "rollback_cell.csv"
    csv_path.write_text(
        "# model,x,y,z,rx,ry,rz,scale\n"
        "a_good.nif,10,20,30,0,0,0,1\n"
        "a_good.nif,40,50,60,0,0,0,2\n"
        "a_good.nif,70,80,90,0,0,0,1\n",
        encoding="utf-8",
    )

    def state():
        active = bpy.context.view_layer.objects.active
        return {
            "ids": {
                item.as_pointer(): (item.name, item.users, item.use_fake_user)
                for item in bpy.data.user_map()
            },
            "links": {
                collection.as_pointer(): (
                    {obj.as_pointer() for obj in collection.objects},
                    {child.as_pointer() for child in collection.children},
                )
                for collection in [bpy.context.scene.collection, *bpy.data.collections]
            },
            "selected": {obj.as_pointer() for obj in bpy.context.selected_objects},
            "active": active.as_pointer() if active else None,
            "mode": bpy.context.mode,
        }

    def expect_cancel(invoke, expected):
        try:
            status = invoke()
        except RuntimeError as error:
            assert expected in str(error), str(error)
            assert "cleanup failed" not in str(error), str(error)
        else:
            assert status == {"CANCELLED"}, status

    parse = batch.parse_and_decode_many

    def named_results(*args, **kwargs):
        results = parse(*args, **kwargs)
        for result in results:
            assert result.error is None
            assert len(result.meshes) == 2
            for index, data in enumerate(result.meshes):
                data.name = f"{result.path.stem}_{index}"
        return results

    completed = []
    materialise = batch.mesh_data_to_blender
    for collection_per_file in (False, True):
        for all_fail in (False, True):
            before = state()
            previous_ids = set(bpy.data.user_map())
            previous_objects = set(bpy.data.objects)
            previous_meshes = set(bpy.data.meshes)
            observed = []

            def fail_second(data, *, bpy, all_fail=all_fail, observed=observed):
                mesh = materialise(data, bpy=bpy)
                if data.name == "b_bad_1" or (all_fail and data.name.endswith("_1")):
                    observed.append(data.name)
                    bpy.ops.object.select_all(action="DESELECT")
                    bpy.context.view_layer.objects.active = None
                    raise ValueError("injected batch materialization failure")
                return mesh

            with (
                patch.object(batch, "parse_and_decode_many", named_results),
                patch.object(batch, "mesh_data_to_blender", fail_second),
            ):
                status = bpy.ops.nifblend.import_batch(
                    directory=str(root),
                    recursive=False,
                    collection_per_file=collection_per_file,
                    max_workers=2,
                )
            if all_fail:
                assert status == {"CANCELLED"}
                assert len(observed) == 3
                assert state() == before
            else:
                assert status == {"FINISHED"}
                assert observed == ["b_bad_1"]
                objects = set(bpy.data.objects) - previous_objects
                meshes = set(bpy.data.meshes) - previous_meshes
                assert {obj.name for obj in objects} == {
                    "a_good_0",
                    "a_good_1",
                    "c_later_0",
                    "c_later_1",
                }
                assert len(meshes) == 4 and meshes == {obj.data for obj in objects}
                assert all(len(obj.users_collection) == 1 for obj in objects)
                if collection_per_file:
                    assert {obj.users_collection[0].name for obj in objects} == {
                        "a_good",
                        "c_later",
                    }
                for key in ("selected", "active", "mode"):
                    assert state()[key] == before[key]
                bpy.data.batch_remove(ids=set(bpy.data.user_map()) - previous_ids)
                assert state() == before
            completed.append(f"batch_collections_{collection_per_file}_all_fail_{all_fail}")

    def invoke_cell(instance_duplicates=True):
        return bpy.ops.nifblend.import_cell(
            filepath=str(csv_path),
            mesh_root=str(root),
            normalize_location=False,
            instance_duplicates=instance_duplicates,
            exclude_prefixes="",
            worker_count=2,
        )

    for instance_duplicates in (False, True):
        for phase in ("mesh", "placement", "success"):
            before = state()
            previous_ids = set(bpy.data.user_map())
            previous_objects = set(bpy.data.objects)
            previous_meshes = set(bpy.data.meshes)
            calls = []

            def fail_mesh(data, *, calls=calls):
                mesh = materialise(data, bpy=bpy)
                calls.append(mesh.name)
                if len(calls) == 2:
                    raise ValueError("injected cell materialization failure")
                return mesh

            rotation = cell.bethesda_euler_to_blender

            def fail_placement(*args, calls=calls, rotation=rotation):
                calls.append(args)
                if len(calls) == 3:
                    bpy.ops.object.select_all(action="DESELECT")
                    bpy.context.view_layer.objects.active = None
                    raise ValueError("injected cell placement failure")
                return rotation(*args)

            if phase == "success":
                assert invoke_cell(instance_duplicates) == {"FINISHED"}
                objects = set(bpy.data.objects) - previous_objects
                meshes = set(bpy.data.meshes) - previous_meshes
                assert len(objects) == 6
                assert len(meshes) == (2 if instance_duplicates else 6)
                assert meshes == {obj.data for obj in objects}
                assert all(mesh.users == (3 if instance_duplicates else 1) for mesh in meshes)
                assert {tuple(obj.location) for obj in objects} == {
                    (10, 20, 30),
                    (40, 50, 60),
                    (70, 80, 90),
                }
                assert all(
                    len(obj.data.vertices) == 3 and len(obj.data.polygons) == 1 for obj in objects
                )
                bpy.data.batch_remove(ids=set(bpy.data.user_map()) - previous_ids)
            else:
                attribute, callback = (
                    ("mesh_data_to_blender", fail_mesh)
                    if phase == "mesh"
                    else ("bethesda_euler_to_blender", fail_placement)
                )
                with patch.object(cell, attribute, callback):
                    expect_cancel(
                        lambda duplicate=instance_duplicates: invoke_cell(duplicate),
                        "injected cell",
                    )
                assert len(calls) == (2 if phase == "mesh" else 3)
            assert state() == before, (instance_duplicates, phase)
            completed.append(f"cell_instances_{instance_duplicates}_{phase}")

    before = state()
    empty_results = [
        batch.BatchFileResult(path=root / "a_good.nif", error="injected decode failure")
    ]
    with patch.object(cell, "parse_and_decode_many", return_value=empty_results):
        assert invoke_cell() == {"CANCELLED"}
    assert state() == before
    completed.append("cell_empty")

    bpy.ops.object.mode_set(mode="EDIT")
    before = state()
    expect_cancel(lambda: bpy.ops.nifblend.import_batch(directory=str(root)), "Object Mode")
    expect_cancel(invoke_cell, "Object Mode")
    assert state() == before
    bpy.ops.object.mode_set(mode="OBJECT")
    completed.append("batch_cell_edit_mode_rejected")
    return completed


def _check_batch_cell_geometry(
    profile: Path, cases: list, *, expected_worlds=None, normalize_location=False
) -> list[dict]:
    import bpy
    import numpy as np

    def signature(positions, triangles):
        return tuple(map(tuple, positions)), tuple(map(tuple, triangles))

    def object_signature(obj):
        return signature(
            [tuple(vertex.co) for vertex in obj.data.vertices],
            [tuple(polygon.vertices) for polygon in obj.data.polygons],
        )

    def check_worlds(objects, reference):
        pending = list(reference)
        largest_error = 0.0
        largest_position_error = 0.0
        for obj in objects:
            geometry = object_signature(obj)
            actual = np.array(obj.matrix_world)
            matches = [
                (float(np.max(np.abs(actual - world))), index)
                for index, (key, world) in enumerate(pending)
                if key == geometry
            ]
            assert matches, obj.name
            error, index = min(matches)
            assert error < 2e-4, (obj.name, actual, pending[index][1])
            _, world = pending.pop(index)
            local = np.array(geometry[0])
            expected_positions = local @ world[:3, :3].T + world[:3, 3]
            actual_positions = np.array(
                [tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]
            )
            matrix_delta = np.abs(actual - world)
            propagated_error = np.abs(local) @ matrix_delta[:3, :3].T + matrix_delta[:3, 3]
            roundoff = (
                8
                * np.finfo(np.float32).eps
                * (np.abs(local) @ np.abs(actual[:3, :3]).T + np.abs(actual[:3, 3]))
            )
            position_error = np.abs(actual_positions - expected_positions)
            assert np.all(position_error <= propagated_error + roundoff + 1e-6), obj.name
            largest_position_error = max(largest_position_error, float(position_error.max()))
            largest_error = max(largest_error, error)
        assert not pending
        return largest_error, largest_position_error

    results = []
    for source, expected in cases:
        directory = "geometry_normalized" if normalize_location else "geometry_selection"
        root = profile / directory / source.stem
        root.mkdir(parents=True)
        local_path = root / source.name
        local_path.write_bytes(source.read_bytes())
        csv_path = root / "placements.csv"
        csv_path.write_text(
            "# model,x,y,z,rx,ry,rz,scale\n"
            f"{source.name},0,0,0,0,0,0,1\n"
            f"{source.name},10,20,30,0,0,90,2\n",
            encoding="utf-8",
        )
        wanted = Counter(signature(*geometry) for geometry in expected)
        reference = []
        previous_ids = set(bpy.data.user_map())
        try:
            status = bpy.ops.nifblend.import_nif(filepath=str(local_path))
            assert status == ({"FINISHED"} if expected else {"CANCELLED"})
            bpy.context.view_layer.update()
            objects = [
                item
                for item in set(bpy.data.user_map()) - previous_ids
                if isinstance(item, bpy.types.Object) and item.type == "MESH"
            ]
            assert Counter(object_signature(obj) for obj in objects) == wanted
            reference = [(object_signature(obj), np.array(obj.matrix_world)) for obj in objects]
            authored = (expected_worlds or {}).get(source)
            if authored is not None:
                reference = [
                    (signature(*geometry), np.array(world))
                    for geometry, world in zip(expected, authored, strict=True)
                ]
                check_worlds(objects, reference)
        finally:
            created = set(bpy.data.user_map()) - previous_ids
            if created:
                bpy.data.batch_remove(ids=created)
        assert set(bpy.data.user_map()) == previous_ids
        placements = [
            np.eye(4),
            np.array([[0, 2, 0, 10], [-2, 0, 0, 20], [0, 0, 2, 30], [0, 0, 0, 1.0]]),
        ]
        if normalize_location:
            for placement in placements:
                placement[:3, 3] -= (5, 10, 15)
        max_matrix_error = 0.0
        max_position_error = 0.0
        for mode in ("batch", "cell"):
            for enabled in (False, True):
                previous_ids = set(bpy.data.user_map())
                previous_objects = set(bpy.data.objects)
                previous_meshes = set(bpy.data.meshes)
                try:
                    if mode == "batch":
                        status = bpy.ops.nifblend.import_batch(
                            directory=str(root),
                            recursive=False,
                            collection_per_file=enabled,
                            max_workers=2,
                        )
                    else:
                        status = bpy.ops.nifblend.import_cell(
                            filepath=str(csv_path),
                            mesh_root=str(root),
                            instance_duplicates=enabled,
                            normalize_location=normalize_location,
                            exclude_prefixes="",
                            worker_count=2,
                        )
                    assert status == ({"FINISHED"} if expected else {"CANCELLED"})
                    bpy.context.view_layer.update()
                    objects = set(bpy.data.objects) - previous_objects
                    assert all(obj.type == "MESH" for obj in objects)
                    repeat = 2 if mode == "cell" else 1
                    actual = Counter(
                        signature(
                            [tuple(vertex.co) for vertex in obj.data.vertices],
                            [tuple(polygon.vertices) for polygon in obj.data.polygons],
                        )
                        for obj in objects
                    )
                    assert actual == Counter(
                        {key: count * repeat for key, count in wanted.items()}
                    ), (source.name, mode, enabled)
                    placed_reference = (
                        [
                            (key, placement @ world)
                            for placement in placements
                            for key, world in reference
                        ]
                        if mode == "cell"
                        else reference
                    )
                    matrix_error, position_error = check_worlds(objects, placed_reference)
                    max_matrix_error = max(max_matrix_error, matrix_error)
                    max_position_error = max(max_position_error, position_error)
                    meshes = set(bpy.data.meshes) - previous_meshes
                    assert len(meshes) == len(expected) * (
                        2 if mode == "cell" and not enabled else 1
                    )
                    assert meshes == {obj.data for obj in objects}
                    assert all(len(obj.users_collection) == 1 for obj in objects)
                    if not expected:
                        assert set(bpy.data.user_map()) == previous_ids
                    if mode == "cell" and expected:
                        assert all(mesh.users == (2 if enabled else 1) for mesh in meshes)
                finally:
                    created = set(bpy.data.user_map()) - previous_ids
                    if created:
                        bpy.data.batch_remove(ids=created)
                assert set(bpy.data.user_map()) == previous_ids
        results.append(
            {
                "sample": source.name,
                "meshes_per_file": len(expected),
                "vertices_per_file": sum(len(positions) for positions, _ in expected),
                "triangles_per_file": sum(len(triangles) for _, triangles in expected),
                "batch_modes": 2,
                "cell_modes": 2,
                "local_positions_and_triangles_exact": True,
                "source_world_reference": "authored" if authored is not None else "single_import",
                "matrix_max_error": max_matrix_error,
                "world_position_max_error": max_position_error,
                "world_positions_checked": True,
                "normalized": normalize_location,
            }
        )
    return results


def _check_geometry_selection(profile: Path, extension: ModuleType) -> list[dict]:
    reader = importlib.import_module(extension.__name__ + ".io.block_table")
    blocks = importlib.import_module(extension.__name__ + ".format.generated.blocks")
    structs = importlib.import_module(extension.__name__ + ".format.generated.structs")
    base = importlib.import_module(extension.__name__ + ".format.base")
    with (profile / "rollback.nif").open("rb") as stream:
        dynamic_table = reader.read_nif(stream)
    expected = []
    for index, shape in enumerate(dynamic_table.blocks):
        if not isinstance(shape, blocks.BSTriShape):
            continue
        dynamic = blocks.BSDynamicTriShape(
            **{field.name: getattr(shape, field.name) for field in fields(shape)}
        )
        dynamic.vertices = [
            structs.Vector4(row.vertex.x + 25 + index, row.vertex.y - 10, row.vertex.z + 7, 0.5)
            for row in shape.vertex_data
        ]
        dynamic.dynamic_data_size = 16 * len(dynamic.vertices)
        dynamic_table.blocks[index] = dynamic
        expected.append(
            (
                [(vertex.x, vertex.y, vertex.z) for vertex in dynamic.vertices],
                [(triangle.v1, triangle.v2, triangle.v3) for triangle in dynamic.triangles],
            )
        )
    assert len(expected) == 2
    dynamic_path = profile / "dynamic_geometry.nif"
    with dynamic_path.open("wb") as stream:
        reader.write_nif(stream, dynamic_table)
    cases = [(dynamic_path, expected)]

    def node_fields(name):
        payload = name.encode("ascii")
        return dict(
            name=structs.string(
                string=structs.SizedString(length=len(payload), value=list(payload))
            ),
            translation=structs.Vector3(),
            velocity=structs.Vector3(),
            rotation=structs.Matrix33(m11=1, m22=1, m33=1),
            scale=1,
        )

    for collision_only in (False, True):
        positions = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        scene_blocks = [
            blocks.NiNode(
                **node_fields("Scene"),
                num_children=1 if collision_only else 2,
                children=[1] if collision_only else [1, 4],
            ),
            blocks.RootCollisionNode(**node_fields("Collision"), num_children=1, children=[2]),
            blocks.NiTriShape(**node_fields("Hidden"), data=3, skin_instance=-1),
            blocks.NiTriShapeData(
                bounding_sphere=structs.NiBound(center=structs.Vector3(), radius=2),
                num_vertices=3,
                has_vertices=True,
                vertices=[structs.Vector3(*point) for point in positions],
                num_triangles=1,
                num_triangle_points=3,
                has_triangles=True,
                triangles=[structs.Triangle(0, 1, 2)],
            ),
        ]
        if not collision_only:
            scene_blocks.append(
                blocks.NiTriShape(**node_fields("Visible"), data=3, skin_instance=-1)
            )
        table = reader.BlockTable(
            header=structs.Header(version=0x04000002),
            blocks=scene_blocks,
            footer=structs.Footer(num_roots=1, roots=[0]),
            ctx=base.ReadContext(version=0x04000002),
        )
        path = profile / f"morrowind_collision_only_{collision_only}.nif"
        with path.open("wb") as stream:
            reader.write_nif(stream, table)
        cases.append((path, [] if collision_only else [(positions, [(0, 1, 2)])]))
    return _check_batch_cell_geometry(profile, cases)


def _check_batch_cell_transforms(profile: Path, extension: ModuleType) -> list[dict]:
    reader = importlib.import_module(extension.__name__ + ".io.block_table")
    blocks = importlib.import_module(extension.__name__ + ".format.generated.blocks")
    structs = importlib.import_module(extension.__name__ + ".format.generated.structs")
    with (profile / "rollback.nif").open("rb") as stream:
        table = reader.read_nif(stream)
    shapes = [block for block in table.blocks if isinstance(block, blocks.BSTriShape)]
    assert len(shapes) == 2
    for shape in shapes:
        shape.skin = shape.shader_property = shape.alpha_property = -1
    shapes[0].translation = structs.Vector3(1, 2, 3)
    shapes[0].rotation = structs.Matrix33(m11=1, m22=1, m33=1)
    shapes[0].scale = 2
    shapes[1].translation = structs.Vector3(-1, 2, -3)
    shapes[1].rotation = structs.Matrix33(m13=1, m22=1, m31=-1)
    shapes[1].scale = -0.25
    table.blocks = [
        blocks.NiNode(
            name=structs.string(index=0xFFFFFFFF),
            translation=structs.Vector3(10, 20, 30),
            rotation=structs.Matrix33(m12=-1, m21=1, m33=1),
            scale=2,
            num_children=2,
            children=[1, 3],
        ),
        blocks.NiNode(
            name=structs.string(index=0xFFFFFFFF),
            translation=structs.Vector3(3, 4, 5),
            rotation=structs.Matrix33(m11=1, m23=-1, m32=1),
            scale=0.5,
            num_children=1,
            children=[2],
        ),
        *shapes,
    ]
    table.footer = structs.Footer(num_roots=1, roots=[0])
    source = profile / "source_transforms.nif"
    with source.open("wb") as stream:
        reader.write_nif(stream, table)
    expected = [
        (
            [(row.vertex.x, row.vertex.y, row.vertex.z) for row in shape.vertex_data],
            [(tri.v1, tri.v2, tri.v3) for tri in shape.triangles],
        )
        for shape in shapes
    ]
    expected_worlds = {
        source: [
            [[0, 0, 2, 5], [2, 0, 0, 27], [0, 2, 0, 42], [0, 0, 0, 1]],
            [[0, 0.5, 0, 6], [0, 0, -0.5, 18], [0.5, 0, 0, 24], [0, 0, 0, 1]],
        ]
    }
    return [
        result
        for normalize in (False, True)
        for result in _check_batch_cell_geometry(
            profile,
            [(source, expected)],
            expected_worlds=expected_worlds,
            normalize_location=normalize,
        )
    ]


def _check_export_failure_preservation(profile: Path, extension: ModuleType) -> list[str]:
    import bpy

    bpy.ops.object.select_all(action="DESELECT")
    mesh = bpy.data.meshes.new("Export Safety Mesh")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh.update()
    mesh_object = bpy.data.objects.new("ExportSafety", mesh)
    bpy.context.collection.objects.link(mesh_object)
    mesh_object.select_set(True)
    bpy.context.view_layer.objects.active = mesh_object
    armature = bpy.data.objects.new("ExportSafetyRig", bpy.data.armatures.new("ExportSafetyRig"))
    bpy.context.collection.objects.link(armature)
    armature.animation_data_create()
    armature.animation_data.action = bpy.data.actions.new("ExportSafetyAction")

    output_root = profile / "export_safety"
    output_root.mkdir()
    single_path = output_root / "single.nif"
    kf_path = output_root / "animation.kf"
    batch_dir = output_root / "batch"
    batch_path = batch_dir / f"{mesh_object.name}.nif"
    writer_module = importlib.import_module(extension.__name__ + ".io.writer")
    cases = (
        (
            "NIF",
            extension.export_nif,
            single_path,
            lambda: bpy.ops.nifblend.export_nif(filepath=str(single_path)),
        ),
        (
            "KF",
            extension.export_kf,
            kf_path,
            lambda: bpy.ops.nifblend.export_kf(
                filepath=str(kf_path), target_armature=armature.name, version_preset="SKYRIM_SE"
            ),
        ),
        (
            "batch",
            extension.export_batch,
            batch_path,
            lambda: bpy.ops.nifblend.export_batch(directory=str(batch_dir), overwrite=True),
        ),
    )

    def fail_serialization(stream, table):
        stream.write(b"partial output")
        raise struct.error("injected export safety failure")

    def fail_replace(*args):
        raise OSError("injected export safety failure")

    completed = []
    for label, module, path, invoke in cases:
        assert invoke() == {"FINISHED"}
        original = path.read_bytes()
        assert original
        contents = set(path.parent.iterdir())
        for phase in ("serialize", "replace"):
            target, attribute, failure = (
                (module, "write_nif", fail_serialization)
                if phase == "serialize"
                else (writer_module.os, "replace", fail_replace)
            )
            with patch.object(target, attribute, failure):
                try:
                    status = invoke()
                except RuntimeError as error:
                    assert "injected export safety failure" in str(error)
                else:
                    assert status == {"CANCELLED"}
            assert path.read_bytes() == original
            assert set(path.parent.iterdir()) == contents
        completed.append(label)
    return completed


def _probe_entry() -> None:
    import bpy

    profile = Path(os.environ["NIFBLEND_SMOKE_ROOT"]).resolve()
    checks = _check_installed(profile)

    def finish() -> float | None:
        try:
            next(checks)
        except StopIteration as completed:
            result = completed.value
        except Exception:
            result = {"ok": False, "traceback": traceback.format_exc()}
        else:
            return 0.1
        (profile / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        if not bpy.app.background:
            bpy.ops.wm.quit_blender()
        return None

    if bpy.app.background:
        while finish() is not None:
            pass
    else:
        bpy.app.timers.register(finish, first_interval=1.0, persistent=True)


def main() -> int:
    from build_extension import _find_blender

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", help="Path to the Blender executable")
    parser.add_argument("--gui", action="store_true", help="Use a self-closing GUI process")
    args = parser.parse_args()
    blender = args.blender or _find_blender()
    with tempfile.TemporaryDirectory(
        prefix="nifblend_smoke_", ignore_cleanup_errors=True
    ) as temporary:
        profile = Path(temporary).resolve()
        environment = os.environ.copy()
        for variable, directory in (
            ("BLENDER_USER_RESOURCES", "resources"),
            ("BLENDER_USER_CONFIG", "config"),
            ("BLENDER_USER_SCRIPTS", "scripts"),
            ("TEMP", "temp"),
            ("TMP", "temp"),
            ("TMPDIR", "temp"),
        ):
            path = profile / directory
            path.mkdir(exist_ok=True)
            environment[variable] = str(path)
        environment["NIFBLEND_SMOKE_ROOT"] = str(profile)
        environment.pop("PYTHONPATH", None)
        environment.pop("PYTHONHOME", None)
        commands = [
            [
                sys.executable,
                str(ROOT / "scripts" / "build_extension.py"),
                "--blender",
                blender,
                "--output",
                str(profile / "nifblend.zip"),
            ],
            [
                blender,
                *([] if args.gui else ["--background"]),
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python",
                str(Path(__file__).resolve()),
                "--",
                "--probe",
            ],
        ]
        for command in commands:
            try:
                completed = subprocess.run(
                    command,
                    cwd=profile,
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=180,
                    check=True,
                )
            except subprocess.CalledProcessError as error:
                print(error.stdout + error.stderr, file=sys.stderr)
                return 1
        result_path = profile / "result.json"
        if not result_path.is_file():
            print(completed.stdout + completed.stderr, file=sys.stderr)
            raise RuntimeError("Blender did not produce a smoke-test result")
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if not result["ok"]:
            print(completed.stdout + completed.stderr, file=sys.stderr)
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 1


if __name__ == "__main__":
    if "--probe" in sys.argv:
        _probe_entry()
    else:
        raise SystemExit(main())
