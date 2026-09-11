"""Batch NIF import operator (Phase 7 step 27).

Walks a folder for ``*.nif`` files, parses + decodes each one in a thread
pool (I/O + numpy work — releases the GIL on the read side), then
materialises the resulting :class:`~nifblend.bridge.mesh_in.MeshData`
objects on the main thread (Blender's ``bpy.data.*`` collections are not
thread-safe, so we never touch them from worker threads).

The two phases are exposed as standalone helpers
(:func:`discover_nif_files`, :func:`parse_and_decode`,
:func:`materialise_batch_results`) so the headless test suite can drive
the parallel parser without a real ``bpy`` and so callers (e.g. a future
performance harness) can reuse the same parse path.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

import bpy
import numpy as np
import numpy.typing as npt
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ImportHelper

from ..bridge.armature_in import compute_world_transforms
from ..bridge.external_assets import PrefsExternalAssetResolver
from ..bridge.games.starfield import (
    resolve_bsgeometry_bone_palette,
    starfield_skin_to_skin_data,
    walk_bsgeometry_external,
)
from ..bridge.import_snapshot import ImportSnapshot
from ..bridge.mesh_in import (
    BSGeometryMeshRef,
    MeshData,
    bsgeometry_mesh_refs,
    bssubindextrishape_to_mesh_data,
    bstrishape_to_mesh_data,
    mesh_data_to_blender,
    morrowind_collision_indices,
    nitrishape_to_mesh_data,
    nitristrips_to_mesh_data,
)
from ..bridge.mesh_props import apply_fo76_slots_to_mesh
from ..bridge.object_props import apply_profile_to_object
from ..bridge.skin_in import SkinData, apply_skin_to_object
from ..format.generated.blocks import (
    BSDynamicTriShape,
    BSGeometry,
    BSSubIndexTriShape,
    BSTriShape,
    NiTriShape,
    NiTriShapeData,
    NiTriStrips,
    NiTriStripsData,
)
from ..format.versions import GameProfile, detect_profile
from ..io.block_table import BlockTable, read_nif
from ..preferences import data_root_for, get_prefs

__all__ = [
    "BatchFileResult",
    "NIFBLEND_OT_import_batch",
    "StarfieldMeshMetadata",
    "discover_nif_files",
    "materialise_batch_results",
    "parse_and_decode",
    "parse_and_decode_many",
]


@dataclass(slots=True)
class StarfieldMeshMetadata:
    """Plain data retained by the worker for main-thread folder construction."""

    refs: list[BSGeometryMeshRef]
    lod_index: int
    bone_names: list[str]
    skin: SkinData | None
    version: tuple[int, int, int]


@dataclass(slots=True)
class BatchFileResult:
    """One parsed file's worth of decoded geometry, ready to materialise."""

    path: Path
    meshes: list[MeshData] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    error: str | None = None
    world_transforms: list[npt.NDArray[np.float32] | None] = field(default_factory=list)
    starfield_meshes: dict[int, StarfieldMeshMetadata] = field(default_factory=dict)

    def iter_meshes(self) -> Iterator[tuple[MeshData, npt.NDArray[np.float32] | None]]:
        """Pair meshes with source placement; omitted transforms mean identity."""
        return zip(
            self.meshes, self.world_transforms or [None] * len(self.meshes), strict=True
        )


# ---- discovery ------------------------------------------------------------


def discover_nif_files(root: Path | str, *, recursive: bool = True) -> list[Path]:
    """Return every ``*.nif`` file under ``root`` (case-insensitive on Windows).

    Returned in stable sorted order so importer behaviour is deterministic.
    Symlinks are followed only one level (``Path.rglob`` default) to avoid
    accidental cycles.
    """
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(root)
    pattern = "**/*.nif" if recursive else "*.nif"
    # Case-insensitive match on Windows happens for free via the OS; on
    # POSIX we also accept ``*.NIF`` so cross-platform mods import the same.
    found: set[Path] = set()
    for pat in (pattern, pattern.replace(".nif", ".NIF")):
        for p in root.glob(pat):
            if p.is_file():
                found.add(p)
    return sorted(found)


# ---- pure parse + decode (thread-safe) -----------------------------------


def parse_and_decode(
    path: Path | str,
    *,
    starfield_data: str = "",
    resolution_mode: str = "CASE_INSENSITIVE",
) -> BatchFileResult:
    """Read a NIF and decode every supported geometry block into ``MeshData``.

    Pure / thread-safe: opens the file, walks the block table, runs the
    bridge's ``*_to_mesh_data`` decoders. Touches no ``bpy`` state. Errors
    are captured on the result rather than raised so a single bad file
    doesn't cancel a 1000-file batch.

    Starfield sidecars are opt-in via an explicit Data root and resolution
    mode. Callers must snapshot these strings before starting worker threads.
    No preferences, RNA properties or Blender datablocks are read here.
    """
    path = Path(path)
    result = BatchFileResult(path=path)
    try:
        with open(path, "rb") as fh:
            table = read_nif(fh)
        world_transforms = compute_world_transforms(table)
    except Exception as exc:  # surface to the operator's report dialog
        result.error = f"read failed: {exc}"
        return result

    collision_indices = morrowind_collision_indices(table)
    for block_index, block in enumerate(table.blocks):
        if block_index in collision_indices:
            result.skipped.append(f"{type(block).__name__} (Morrowind collision subtree)")
            continue
        try:
            if isinstance(block, BSGeometry):
                _decode_starfield(
                    block,
                    table,
                    result,
                    world_transforms.get(block_index),
                    starfield_data=starfield_data,
                    resolution_mode=resolution_mode,
                )
                continue
            mdata = _decode_block(block, table)
        except Exception as exc:
            result.skipped.append(f"{type(block).__name__} (decode failed: {exc})")
            continue
        if mdata is None:
            result.skipped.append(type(block).__name__)
        else:
            result.meshes.append(mdata)
            result.world_transforms.append(world_transforms.get(block_index))
    return result


def parse_and_decode_many(
    paths: list[Path] | list[str],
    *,
    max_workers: int | None = None,
    starfield_data: str = "",
    resolution_mode: str = "CASE_INSENSITIVE",
) -> list[BatchFileResult]:
    """Parallel version of :func:`parse_and_decode` over ``paths``.

    Uses a thread pool because the bottleneck is file I/O + numpy bulk
    array reads; both release the GIL. Result order matches input order.
    """
    if not paths:
        return []
    workers = max_workers if max_workers and max_workers > 0 else min(
        32, (os.cpu_count() or 1) + 4
    )
    with ThreadPoolExecutor(max_workers=workers) as pool:
        decode = partial(
            parse_and_decode, starfield_data=starfield_data, resolution_mode=resolution_mode
        )
        return list(pool.map(decode, paths))


def _decode_starfield(
    block: BSGeometry,
    table: BlockTable,
    result: BatchFileResult,
    world: npt.NDArray[np.float32] | None,
    *,
    starfield_data: str,
    resolution_mode: str,
) -> None:
    version = (table.ctx.version, table.ctx.user_version, table.ctx.bs_version)
    if detect_profile(*version) != GameProfile.STARFIELD:
        result.skipped.append("BSGeometry (external geometry requires a Starfield NIF)")
        return
    if not starfield_data:
        result.skipped.append("BSGeometry (Starfield Data root is not configured)")
        return
    resolver = PrefsExternalAssetResolver(data_root=starfield_data, mode=resolution_mode)
    refs = bsgeometry_mesh_refs(block)
    palette = resolve_bsgeometry_bone_palette(block, table) or []
    if len(palette) != len(set(palette)) or any(not name for name in palette):
        raise ValueError("Invalid Starfield bone palette")
    imports, warnings = walk_bsgeometry_external(
        block, resolver=resolver, name_prefix="BSGeometry_"
    )
    result.skipped.extend(f"BSGeometry ({warning})" for warning in warnings)
    if not imports and not warnings:
        result.skipped.append("BSGeometry (no populated external mesh slots)")
    for imported in imports:
        skin = starfield_skin_to_skin_data(imported.mesh, palette)
        if skin is not None and np.any(skin.bone_indices >= len(palette)):
            result.skipped.append(
                f"BSGeometry LOD{imported.lod_index} (invalid source bone palette)"
            )
            continue
        result.starfield_meshes[len(result.meshes)] = StarfieldMeshMetadata(
            refs, imported.lod_index, palette, skin, version
        )
        result.meshes.append(imported.mesh)
        result.world_transforms.append(world)
    if imports:
        result.skipped.append(
            "Starfield materials and external skeletons (not imported by folder/cell import)"
        )


# ---- main-thread materialisation -----------------------------------------


def materialise_batch_results(
    results: list[BatchFileResult],
    *,
    bpy: Any = None,
    collection_per_file: bool = True,
) -> tuple[int, list[str]]:
    """Turn batch parse results into Blender objects on the main thread.

    Returns ``(imported_count, error_messages)``. ``error_messages``
    aggregates per-file failures and per-block decode skips so the operator
    can roll them into a single user-facing report.

    When ``collection_per_file`` is True each file's meshes are linked into
    a fresh :class:`bpy.types.Collection` named after the file's stem;
    otherwise everything is parented to the active scene collection.
    Failed files are rolled back individually; earlier successes are retained.
    Cleanup failures raise rather than continuing with partial data.
    Source matrices use column order when assigned as nested RNA sequences.
    """
    if bpy is None:
        import bpy as bpy

    if getattr(bpy.context, "mode", "OBJECT") != "OBJECT":
        raise RuntimeError("Switch to Object Mode before importing NIFs")
    scene = bpy.context.scene
    root_collection = scene.collection if scene is not None else None

    imported = 0
    errors: list[str] = []
    for res in results:
        if res.error is not None:
            errors.append(f"{res.path.name}: {res.error}")
            continue
        if res.skipped:
            errors.append(
                f"{res.path.name}: skipped {len(res.skipped)} block(s) "
                f"({sorted(set(res.skipped))})"
            )
        if not res.meshes:
            continue
        snapshot = ImportSnapshot(bpy, bpy.context)
        try:
            target = root_collection
            if target is None:
                raise RuntimeError("No scene collection available for import")
            if collection_per_file:
                target = bpy.data.collections.new(res.path.stem)
                root_collection.children.link(target)
            for mesh_index, (mdata, world) in enumerate(res.iter_meshes()):
                metadata = res.starfield_meshes.get(mesh_index)
                if metadata is None:
                    mesh = mesh_data_to_blender(mdata, bpy=bpy)
                else:
                    mesh = mesh_data_to_blender(mdata, bpy=bpy, smooth_faces=True)
                    apply_fo76_slots_to_mesh(mesh, metadata.refs)
                    mesh.nifblend_shape.starfield_lod_index = metadata.lod_index
                    mesh.nifblend_shape.starfield_bone_names = json.dumps(metadata.bone_names)
                obj = bpy.data.objects.new(mesh.name, mesh)
                if metadata is not None:
                    nif_version, user_version, bs_version = metadata.version
                    apply_profile_to_object(
                        obj,
                        profile=GameProfile.STARFIELD,
                        nif_version=nif_version,
                        user_version=user_version,
                        bs_version=bs_version,
                        source_path=str(res.path),
                        block_origin="BSGeometry",
                    )
                    if metadata.skin is not None:
                        apply_skin_to_object(metadata.skin, obj)
                if world is not None:
                    obj.matrix_world = world.T.tolist()
                target.objects.link(obj)
        except Exception as exc:
            try:
                snapshot.rollback()
            except Exception as cleanup_error:
                raise RuntimeError(
                    f"{res.path.name}: materialisation failed: {exc}; "
                    f"cleanup failed: {cleanup_error}"
                ) from cleanup_error
            errors.append(f"{res.path.name}: materialisation failed: {exc}")
        else:
            imported += len(res.meshes)
    return imported, errors


# ---- private helpers ------------------------------------------------------


def _decode_block(block: object, table: BlockTable) -> MeshData | None:
    """Dispatch one block to the matching bridge decoder, or ``None``."""
    if isinstance(block, (BSTriShape, BSDynamicTriShape)):
        return bstrishape_to_mesh_data(block, table)
    if isinstance(block, BSSubIndexTriShape):
        return bssubindextrishape_to_mesh_data(block, table)
    if isinstance(block, NiTriShape):
        data = _resolve_geometry_data(table, block.data, NiTriShapeData)
        if data is None:
            return None
        return nitrishape_to_mesh_data(block, data, table)
    if isinstance(block, NiTriStrips):
        data = _resolve_geometry_data(table, block.data, NiTriStripsData)
        if data is None:
            return None
        return nitristrips_to_mesh_data(block, data, table)
    return None


def _resolve_geometry_data(
    table: BlockTable, ref: int, expected_type: type
) -> object | None:
    if ref is None or ref < 0 or ref == 0xFFFFFFFF:
        return None
    if ref >= len(table.blocks):
        return None
    block = table.blocks[ref]
    if not isinstance(block, expected_type):
        return None
    return block


# ---- operator -------------------------------------------------------------


class NIFBLEND_OT_import_batch(Operator, ImportHelper):
    """Import every ``.nif`` under a folder in one click."""

    bl_idname = "nifblend.import_batch"
    bl_label = "Import NIF Folder (Batch)"
    bl_options = {"REGISTER", "UNDO"}

    # ImportHelper expects a filename_ext; we open a folder picker by
    # consuming only the dirname of self.filepath, but Blender's file dialog
    # still filters in the file list pane.
    filename_ext = ".nif"
    filter_glob: StringProperty(default="*.nif", options={"HIDDEN"})  # type: ignore[valid-type]

    directory: StringProperty(  # type: ignore[valid-type]
        name="Directory",
        subtype="DIR_PATH",
        description="Folder containing .nif files to import",
    )
    recursive: BoolProperty(  # type: ignore[valid-type]
        name="Recursive",
        description="Walk subdirectories",
        default=True,
    )
    collection_per_file: BoolProperty(  # type: ignore[valid-type]
        name="Collection Per File",
        description="Create a Blender collection for each imported NIF",
        default=True,
    )
    max_workers: IntProperty(  # type: ignore[valid-type]
        name="Worker Threads",
        description="0 = auto (min(32, cpu_count + 4))",
        default=0,
        min=0,
        max=64,
    )

    def execute(self, context: bpy.types.Context) -> set[str]:
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            self.report({"ERROR"}, "Switch to Object Mode before importing NIFs")
            return {"CANCELLED"}
        try:
            snapshot = ImportSnapshot(bpy, context)
        except Exception as exc:
            self.report({"ERROR"}, f"Failed to prepare batch import: {exc}")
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
                    {"ERROR"}, f"Batch import cleanup failed; scene may contain partial data: {exc}"
                )
        if failure is not None:
            self.report({"ERROR"}, f"Failed to import NIF folder: {failure}")
        return result

    def _execute(self, context) -> set[str]:
        root = self.directory or os.path.dirname(self.filepath)
        if not root:
            self.report({"ERROR"}, "Pick a folder to import")
            return {"CANCELLED"}
        try:
            paths = discover_nif_files(root, recursive=self.recursive)
        except NotADirectoryError:
            self.report({"ERROR"}, f"Not a directory: {root!r}")
            return {"CANCELLED"}
        if not paths:
            self.report({"WARNING"}, f"No .nif files found under {root!r}")
            return {"CANCELLED"}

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
        results = parse_and_decode_many(paths, max_workers=self.max_workers or None, **options)
        imported, errors = materialise_batch_results(
            results, collection_per_file=self.collection_per_file
        )

        for msg in errors:
            self.report({"WARNING"}, msg)
        if not imported:
            self.report(
                {"WARNING"},
                f"No geometry imported from {len(paths)} file(s)",
            )
            return {"CANCELLED"}
        self.report(
            {"INFO"},
            f"Imported {imported} mesh(es) from {len(paths)} file(s)",
        )
        return {"FINISHED"}
