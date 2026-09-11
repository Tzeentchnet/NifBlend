"""Phase 8e: NifCity-style cell-layout import operator.

Reads a CSV produced by the bundled xEdit ``.pas`` script
(:mod:`nifblend.scripts.blender_export`), parses + decodes every
referenced ``.nif`` in parallel via
:func:`nifblend.ops.import_batch.parse_and_decode_many`, then
materialises one Blender object per CSV row. **Instances**
(``obj.data`` shared) are used for duplicate references so a 50-row
CSV referencing one ``.nif`` produces 1 mesh datablock + 50 objects.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ImportHelper

from ..bridge.cell_csv import (
    bethesda_euler_to_blender,
    compute_origin_offset,
    parse_cell_csv,
    should_skip,
)
from ..bridge.import_snapshot import ImportSnapshot
from ..bridge.mesh_in import mesh_data_to_blender
from ..bridge.mesh_props import apply_fo76_slots_to_mesh
from ..bridge.object_props import apply_profile_to_object
from ..bridge.skin_in import apply_skin_to_object
from ..bridge.textures import is_path_within
from ..format.versions import GameProfile
from ..preferences import data_root_for, get_prefs
from .import_batch import parse_and_decode_many

__all__ = ["NIFBLEND_OT_import_cell"]


class NIFBLEND_OT_import_cell(Operator, ImportHelper):
    """Import a cell layout CSV: parse all referenced NIFs in parallel + place them."""

    bl_idname = "nifblend.import_cell"
    bl_label = "Import Cell (CSV)"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".csv"
    filter_glob: StringProperty(default="*.csv", options={"HIDDEN"})  # type: ignore[valid-type]

    mesh_root: StringProperty(  # type: ignore[valid-type]
        name="Mesh Root",
        description="Folder containing the meshes referenced by the CSV (e.g. Data/Meshes)",
        subtype="DIR_PATH",
        default="",
    )
    normalize_location: BoolProperty(  # type: ignore[valid-type]
        name="Normalize Location",
        description="Subtract the average position so the cell centers on world origin",
        default=True,
    )
    instance_duplicates: BoolProperty(  # type: ignore[valid-type]
        name="Instance Duplicates",
        description="Share one mesh datablock across rows referencing the same NIF",
        default=True,
    )
    exclude_prefixes: StringProperty(  # type: ignore[valid-type]
        name="Exclude Prefixes",
        description="Comma-separated basename prefixes to skip",
        default="marker,fx",
    )
    worker_count: IntProperty(  # type: ignore[valid-type]
        name="Workers",
        description="Threads used for parallel NIF parsing (0 = auto)",
        default=0,
        min=0,
        max=64,
    )

    def execute(self, context: bpy.types.Context) -> set[str]:
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            self.report({"ERROR"}, "Switch to Object Mode before importing a cell")
            return {"CANCELLED"}
        try:
            snapshot = ImportSnapshot(bpy, context)
        except Exception as exc:
            self.report({"ERROR"}, f"Failed to prepare cell import: {exc}")
            return {"CANCELLED"}
        failure = None
        try:
            result = self._execute(context)
        except Exception as exc:
            failure = exc
            result = {"CANCELLED"}
        if result != {"FINISHED"}:
            try:
                snapshot.rollback()
            except Exception as exc:
                self.report(
                    {"ERROR"}, f"Cell import cleanup failed; scene may contain partial data: {exc}"
                )
        if failure is not None:
            self.report({"ERROR"}, f"Failed to import cell {self.filepath!r}: {failure}")
        return result

    def _execute(self, context) -> set[str]:
        try:
            placements = parse_cell_csv(self.filepath)
        except Exception as exc:
            self.report({"ERROR"}, f"Failed to read CSV {self.filepath!r}: {exc}")
            return {"CANCELLED"}

        if not placements:
            self.report({"WARNING"}, "CSV contained no usable rows")
            return {"CANCELLED"}

        prefixes = tuple(p.strip() for p in self.exclude_prefixes.split(",") if p.strip())
        kept = [p for p in placements if not should_skip(p.model_path, prefixes)]
        skipped_prefix = len(placements) - len(kept)

        # Resolve unique mesh paths against the mesh root; preserve a
        # placement→full-path map so per-row failures stay associated.
        unique_relpaths = sorted({p.model_path for p in kept})
        full_paths: dict[str, Path] = {}
        missing: list[str] = []
        mesh_root = Path(self.mesh_root)
        for rel in unique_relpaths:
            full = mesh_root / rel.replace("/", os.sep)
            # Reject any resolved path that escapes mesh_root (e.g. via a
            # `..`-laden or drive-absolute `model` column in a crafted CSV)
            # before ever touching the filesystem.
            if is_path_within(full, mesh_root) and full.exists():
                full_paths[rel] = full
            else:
                missing.append(rel)

        if not full_paths:
            self.report(
                {"ERROR"},
                f"No referenced NIFs exist under {self.mesh_root!r} ({len(missing)} missing)",
            )
            return {"CANCELLED"}

        # Parallel decode (one parse per unique mesh path, even if the
        # CSV references it 50 times).
        max_workers = self.worker_count if self.worker_count > 0 else None
        prefs = get_prefs(context)
        starfield_data = str(data_root_for(GameProfile.STARFIELD, prefs) or "")
        options = {}
        if starfield_data:
            options = {
                "starfield_data": starfield_data,
                "resolution_mode": str(
                    getattr(prefs, "texture_resolution_mode", "CASE_INSENSITIVE")
                    or "CASE_INSENSITIVE"
                ),
            }
        results = parse_and_decode_many(
            list(full_paths.values()),
            max_workers=max_workers,
            **options,
        )

        # Build a single Blender mesh datablock per unique path so
        # duplicate rows get instances.
        mesh_by_relpath: dict[str, list] = {}
        decode_errors: list[str] = []
        path_to_relpath = {v: k for k, v in full_paths.items()}
        for res in results:
            relpath = path_to_relpath.get(res.path)
            if relpath is None:
                continue
            if res.skipped:
                self.report(
                    {"WARNING"},
                    f"{relpath}: skipped {len(res.skipped)} block(s) ({sorted(set(res.skipped))})",
                )
            if res.error:
                decode_errors.append(f"{relpath}: {res.error}")
                continue
            if not res.meshes:
                decode_errors.append(f"{relpath}: no decodable geometry")
                continue
            blender_meshes = []
            for mesh_index, (mdata, world) in enumerate(res.iter_meshes()):
                metadata = res.starfield_meshes.get(mesh_index)
                template = None
                if metadata is None:
                    bm = mesh_data_to_blender(mdata)
                else:
                    bm = mesh_data_to_blender(mdata, smooth_faces=True)
                    apply_fo76_slots_to_mesh(bm, metadata.refs)
                    bm.nifblend_shape.starfield_lod_index = metadata.lod_index
                    bm.nifblend_shape.starfield_bone_names = json.dumps(metadata.bone_names)
                    template = bpy.data.objects.new(bm.name, bm)
                    nif_version, user_version, bs_version = metadata.version
                    apply_profile_to_object(
                        template,
                        profile=GameProfile.STARFIELD,
                        nif_version=nif_version,
                        user_version=user_version,
                        bs_version=bs_version,
                        source_path=str(res.path),
                        block_origin="BSGeometry",
                    )
                    if metadata.skin is not None:
                        apply_skin_to_object(metadata.skin, template)
                blender_meshes.append((bm, world, template))
            mesh_by_relpath[relpath] = blender_meshes

        if not mesh_by_relpath:
            self.report(
                {"WARNING"}, f"No geometry imported; {len(decode_errors)} NIF(s) failed to decode"
            )
            return {"CANCELLED"}

        # Compute and apply position offset.
        offset = compute_origin_offset(kept) if self.normalize_location else (0.0, 0.0, 0.0)

        # Materialise one object per CSV row.
        scene = context.scene
        target_collection = scene.collection if scene is not None else context.collection
        if target_collection is None:
            raise RuntimeError("No collection available for cell import")
        cell_collection = bpy.data.collections.new(Path(self.filepath).stem)
        target_collection.children.link(cell_collection)

        placed = 0
        used_meshes = set()
        for placement in kept:
            blender_meshes = mesh_by_relpath.get(placement.model_path)
            if not blender_meshes:
                continue
            for i, (mesh, world, template) in enumerate(blender_meshes):
                obj_data = (
                    mesh if self.instance_duplicates or mesh not in used_meshes else mesh.copy()
                )
                obj_name = (
                    Path(placement.model_path).stem
                    if i == 0
                    else f"{Path(placement.model_path).stem}_{i}"
                )
                if template is None:
                    obj = bpy.data.objects.new(obj_name, obj_data)
                else:
                    obj = template if mesh not in used_meshes else template.copy()
                    obj.data = obj_data
                    obj.name = obj_name
                obj.location = (
                    placement.location[0] - offset[0],
                    placement.location[1] - offset[1],
                    placement.location[2] - offset[2],
                )
                obj.rotation_mode = "XYZ"
                rotation = tuple(
                    math.remainder(angle, math.tau)
                    for angle in bethesda_euler_to_blender(*placement.rotation_deg)
                )
                obj.rotation_euler = rotation
                obj.scale = (placement.scale, placement.scale, placement.scale)
                if world is not None:
                    from mathutils import Euler, Matrix, Vector

                    placement_matrix = Matrix.LocRotScale(
                        Vector(obj.location), Euler(rotation, "XYZ"), Vector(obj.scale)
                    )
                    obj.matrix_world = placement_matrix @ Matrix(world.tolist())
                cell_collection.objects.link(obj)
                used_meshes.add(mesh)
                placed += 1

        if not placed:
            self.report({"WARNING"}, "No cell objects were placed")
            return {"CANCELLED"}

        if missing:
            self.report(
                {"WARNING"}, f"{len(missing)} referenced NIF(s) missing under {self.mesh_root!r}"
            )
        if decode_errors:
            self.report({"WARNING"}, f"{len(decode_errors)} NIF(s) failed to decode")
        if skipped_prefix:
            self.report({"INFO"}, f"Skipped {skipped_prefix} marker/fx row(s)")
        self.report(
            {"INFO"},
            f"Imported {placed} object(s) from {len(mesh_by_relpath)} unique NIF(s); "
            f"offset=({offset[0]:.1f},{offset[1]:.1f},{offset[2]:.1f})",
        )
        return {"FINISHED"}
