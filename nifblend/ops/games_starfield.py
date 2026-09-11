"""Phase 9d: Starfield-specific operators wired through the bridge.

* :class:`NIFBLEND_OT_starfield_reload_external_mesh` re-runs the
  Phase 9b decoder for the active object's referenced ``.mesh`` file
  using the configured Starfield Data root, replacing the active
  mesh's vertex / triangle data in place.
* :class:`NIFBLEND_OT_starfield_reload_material` (Phase 9i) re-resolves
  and re-decodes the Starfield ``.mat`` JSON manifest stamped on the
  active object's first material slot, rebuilding its Principled-BSDF
  graph in place. Pairs with the reload-mesh op above so a Data-root
  reconfiguration (or a manifest edit on disk) takes effect without a
  full re-import.
"""

from __future__ import annotations

import json
from pathlib import Path

import bpy
import numpy as np
from bpy.types import Operator

from ..bridge.external_assets import PrefsExternalAssetResolver
from ..bridge.games.fallout import normalise_fo76_slots
from ..bridge.games.starfield import (
    StarfieldExternalMeshError,
    decode_external_mesh,
    starfield_skin_to_skin_data,
)
from ..bridge.games.starfield_material import (
    StarfieldMaterialError,
    load_starfield_material,
)
from ..bridge.import_snapshot import ImportSnapshot
from ..bridge.material_in import material_data_to_blender
from ..bridge.material_props import (
    get_starfield_material_path,
    set_starfield_material_path,
)
from ..bridge.mesh_in import BSGeometryMeshRef, mesh_data_to_blender
from ..bridge.mesh_props import apply_fo76_slots_to_mesh, read_fo76_slots_from_mesh
from ..bridge.object_props import object_profile
from ..bridge.skin_in import SkinData, apply_skin_to_object, skin_data_from_vertex_groups
from ..format.versions import GameProfile
from ..preferences import data_root_for, get_prefs

__all__ = [
    "NIFBLEND_OT_starfield_reload_external_mesh",
    "NIFBLEND_OT_starfield_reload_material",
]


class NIFBLEND_OT_starfield_reload_external_mesh(Operator):
    """Re-decode the active mesh's Starfield ``.mesh`` reference."""

    bl_idname = "nifblend.starfield_reload_external_mesh"
    bl_label = "Reload External Mesh"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = getattr(context, "active_object", None)
        if obj is None or getattr(obj, "type", "") != "MESH":
            return False
        return object_profile(obj) == GameProfile.STARFIELD

    def execute(self, context: bpy.types.Context) -> set[str]:
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            self.report({"ERROR"}, "Switch to Object Mode before reloading an external mesh")
            return {"CANCELLED"}
        obj = context.active_object
        if getattr(obj.data, "shape_keys", None) is not None:
            self.report({"ERROR"}, "External mesh reload would discard shape keys")
            return {"CANCELLED"}
        shape = getattr(obj.data, "nifblend_shape", None)
        slots = read_fo76_slots_from_mesh(obj.data)
        active_idx = int(getattr(shape, "starfield_lod_index", 0) or 0)
        slot = next((slot for slot in slots if slot.lod_index == active_idx), None)
        if slot is None:
            self.report({"WARNING"}, "No external mesh slot selected on active object")
            return {"CANCELLED"}

        rel_path = str(getattr(slot, "mesh_path", "") or "")
        if not rel_path:
            self.report({"WARNING"}, "Active slot has no mesh_path")
            return {"CANCELLED"}

        prefs = get_prefs(context)
        data_root = data_root_for(GameProfile.STARFIELD, prefs)
        if not data_root:
            self.report({"ERROR"}, "Starfield Data root is not configured in preferences")
            return {"CANCELLED"}

        mode = str(
            getattr(prefs, "texture_resolution_mode", "CASE_INSENSITIVE") or "CASE_INSENSITIVE"
        )
        resolver = PrefsExternalAssetResolver(data_root=data_root, mode=mode)
        ref = BSGeometryMeshRef(
            lod_index=int(getattr(slot, "lod_index", active_idx) or 0),
            has_mesh=True,
            mesh_path=rel_path,
        )
        internal_lod = getattr(shape, "starfield_internal_lod_index", 0)
        try:
            imp = decode_external_mesh(
                ref,
                resolver=resolver,
                name_prefix=Path(rel_path).stem,
                internal_lod_index=internal_lod,
            )
        except StarfieldExternalMeshError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

        old = obj.data
        try:
            skin, same_topology = _reload_skin(obj, imp.mesh)
            snapshot = ImportSnapshot(bpy, context)
        except Exception as exc:
            self.report({"ERROR"}, f"Cannot reload external mesh: {exc}")
            return {"CANCELLED"}
        try:
            new_mesh = mesh_data_to_blender(imp.mesh, smooth_faces=True)
            apply_fo76_slots_to_mesh(new_mesh, normalise_fo76_slots(slots))
            new_mesh.nifblend_shape.starfield_lod_index = active_idx
            new_mesh.nifblend_shape.starfield_internal_lod_index = internal_lod
            new_mesh.nifblend_shape.starfield_bone_names = getattr(
                shape, "starfield_bone_names", "[]"
            )
            for material in old.materials:
                new_mesh.materials.append(material)
            if same_topology:
                for previous, replacement in zip(old.polygons, new_mesh.polygons, strict=True):
                    replacement.material_index = previous.material_index
            staging = bpy.data.objects.new("NifBlend Reload Staging", new_mesh)
            apply_skin_to_object(skin, staging)
            for previous, replacement in zip(obj.vertex_groups, staging.vertex_groups, strict=True):
                replacement.lock_weight = previous.lock_weight
            if len(obj.vertex_groups):
                staging.vertex_groups.active_index = obj.vertex_groups.active_index
            bpy.data.objects.remove(staging)
            obj.data = new_mesh
        except Exception as exc:
            obj.data = old
            try:
                snapshot.rollback()
            except Exception as cleanup_error:
                self.report({"ERROR"}, f"Reload cleanup failed: {cleanup_error}")
            self.report({"ERROR"}, f"Failed to reload external mesh: {exc}")
            return {"CANCELLED"}
        if getattr(old, "users", 0) == 0 and not getattr(old, "use_fake_user", False):
            try:
                bpy.data.meshes.remove(old)
            except (AttributeError, RuntimeError, TypeError) as exc:
                self.report(
                    {"WARNING"}, f"Reloaded mesh, but could not remove unused old mesh: {exc}"
                )

        self.report(
            {"INFO"}, f"Reloaded {rel_path} (slot {imp.lod_index}, internal LOD {internal_lod})"
        )
        return {"FINISHED"}


def _reload_skin(obj, mesh):
    """Build replacement weights in the object's existing group-index order."""
    palette = json.loads(getattr(obj.data.nifblend_shape, "starfield_bone_names", "[]"))
    if not isinstance(palette, list) or not all(isinstance(name, str) and name for name in palette):
        raise ValueError("Invalid saved Starfield bone palette; reimport the NIF")
    if len(palette) != len(set(palette)):
        raise ValueError("Duplicate saved Starfield bone names; reimport the NIF")
    names = [group.name for group in obj.vertex_groups]
    same_topology = len(obj.data.vertices) == len(mesh.positions) and (
        [tuple(polygon.vertices) for polygon in obj.data.polygons]
        == [tuple(triangle) for triangle in mesh.triangles]
    )
    extras = set(names) - set(palette)
    if not same_topology and (extras or len(obj.data.materials) > 1):
        raise ValueError(
            "Changed topology would discard custom groups or face material assignments"
        )
    result = SkinData(bone_names=names)
    source_skin = starfield_skin_to_skin_data(mesh, palette)
    if source_skin is not None and source_skin.weights.size:
        if not palette or not set(palette).issubset(names):
            raise ValueError("Source bone groups are missing or renamed; reimport the NIF")
        if np.any(source_skin.bone_indices >= len(palette)):
            raise ValueError("Sidecar bone index exceeds the saved NIF palette")
        mapping = np.array([names.index(name) for name in palette], dtype=np.uint32)
        result.vertex_indices = source_skin.vertex_indices
        result.bone_indices = mapping[source_skin.bone_indices]
        result.weights = source_skin.weights
    if extras:
        existing = skin_data_from_vertex_groups(obj, names)
        keep = np.isin(existing.bone_indices, [names.index(name) for name in extras])
        result.vertex_indices = np.concatenate(
            (result.vertex_indices, existing.vertex_indices[keep])
        )
        result.bone_indices = np.concatenate((result.bone_indices, existing.bone_indices[keep]))
        result.weights = np.concatenate((result.weights, existing.weights[keep]))
    return result, same_topology


def _effective_materials(obj):
    slots = getattr(obj, "material_slots", None)
    return [slot.material for slot in slots] if slots is not None else list(obj.data.materials)


class NIFBLEND_OT_starfield_reload_material(Operator):
    """Stage and replace the first effective material with an experimental JSON path.

    Object-linked slots retain their link mode. Data-linked slots on a shared
    mesh use a copy so siblings keep their material assignments and geometry.
    Failed graph creation, stamping or publication restores the original slot
    and removes newly allocated IDs.
    """

    bl_idname = "nifblend.starfield_reload_material"
    bl_label = "Reload JSON Material"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = getattr(context, "active_object", None)
        if obj is None or getattr(obj, "type", "") != "MESH":
            return False
        if object_profile(obj) != GameProfile.STARFIELD:
            return False
        slots = _effective_materials(obj)
        return any(slot is not None and get_starfield_material_path(slot) for slot in slots)

    def execute(self, context: bpy.types.Context) -> set[str]:
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            self.report({"ERROR"}, "Switch to Object Mode before reloading a material")
            return {"CANCELLED"}
        obj = context.active_object
        slots = _effective_materials(obj)
        target_index: int | None = None
        rel_path = ""
        for idx, slot in enumerate(slots):
            if slot is None:
                continue
            stamp = get_starfield_material_path(slot)
            if stamp:
                target_index = idx
                rel_path = stamp
                break
        if target_index is None:
            self.report(
                {"WARNING"},
                "No material slot carries a Starfield .mat path stamp",
            )
            return {"CANCELLED"}

        prefs = get_prefs(context)
        data_root = data_root_for(GameProfile.STARFIELD, prefs)
        if not data_root:
            self.report({"ERROR"}, "Starfield Data root is not configured in preferences")
            return {"CANCELLED"}

        mode = str(
            getattr(prefs, "texture_resolution_mode", "CASE_INSENSITIVE") or "CASE_INSENSITIVE"
        )
        resolver = PrefsExternalAssetResolver(data_root=data_root, mode=mode)
        try:
            mat_data = load_starfield_material(rel_path, resolver=resolver)
        except StarfieldMaterialError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

        old_mesh = obj.data
        old = slots[target_index]
        object_slots = getattr(obj, "material_slots", None)
        object_linked = object_slots is not None and object_slots[target_index].link == "OBJECT"
        try:
            snapshot = ImportSnapshot(bpy, context)
        except Exception as exc:
            self.report({"ERROR"}, f"Cannot prepare material reload: {exc}")
            return {"CANCELLED"}
        try:
            new_material = material_data_to_blender(
                mat_data,
                bpy=bpy,
                resolve_texture=resolver.resolve_texture,
            )
            set_starfield_material_path(new_material, rel_path)
            if object_linked:
                obj.material_slots[target_index].material = new_material
            elif getattr(old_mesh, "users", 1) > 1:
                replacement = old_mesh.copy()
                replacement.materials[target_index] = new_material
                obj.data = replacement
            else:
                old_mesh.materials[target_index] = new_material
        except Exception as exc:
            try:
                obj.data = old_mesh
                if object_linked:
                    obj.material_slots[target_index].material = old
                else:
                    old_mesh.materials[target_index] = old
            except Exception as restore_error:
                self.report({"ERROR"}, f"Material slot restoration failed: {restore_error}")
            try:
                snapshot.rollback()
            except Exception as cleanup_error:
                self.report({"ERROR"}, f"Material reload cleanup failed: {cleanup_error}")
            self.report({"ERROR"}, f"Failed to reload Starfield material: {exc}")
            return {"CANCELLED"}

        if (
            old is not None
            and getattr(old, "users", 0) == 0
            and not getattr(old, "use_fake_user", False)
        ):
            try:
                bpy.data.materials.remove(old)
            except (AttributeError, RuntimeError, TypeError) as exc:
                self.report(
                    {"WARNING"},
                    f"Reloaded material, but could not remove unused old material: {exc}",
                )

        self.report({"INFO"}, f"Reloaded {rel_path}")
        return {"FINISHED"}
