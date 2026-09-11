"""Stage a selected packed Starfield model and its explicit supported dependencies."""

from __future__ import annotations

import io
import json
from pathlib import Path

from ...format.generated.blocks import BSGeometry
from ...format.versions import GameProfile, detect_profile
from ...io.ba2 import BA2Archive, asset_path
from ...io.block_table import read_nif
from ...io.writer import atomic_binary_writer
from ..armature_in import compute_world_transforms
from ..external_assets import mesh_path_candidates
from ..mesh_in import bsgeometry_mesh_refs
from .starfield import find_starfield_material_path
from .starfield_material import decode_starfield_material


def stage_starfield_model(
    archives: list[BA2Archive], name: str, root: Path, *, import_materials: bool = True
) -> Path:
    """Write selected dependencies to an empty caller-owned root; never overwrite files."""
    root = Path(root).resolve()
    if root.exists() and any(root.iterdir()):
        raise ValueError("Starfield staging directory must be empty")
    index = {}
    for archive in archives:
        for key in archive.entries:
            if key in index:
                raise ValueError(f"Ambiguous asset in multiple archives: {key}")
            index[key] = archive
    payloads = {}

    def require(relative):
        relative = asset_path(relative)
        if relative not in index:
            raise ValueError(f"Missing packed dependency: {relative}")
        if relative not in payloads:
            payloads[relative] = index[relative].read(relative)
            if sum(map(len, payloads.values())) > 512 * 1024 * 1024:
                raise ValueError("Selected model exceeds staging size limit")
        return payloads[relative]

    name = asset_path(name)
    if not name.endswith(".nif"):
        raise ValueError("Select a NIF path inside the archive")
    stream = io.BytesIO(require(name))
    table = read_nif(stream)
    if stream.read(1):
        raise ValueError("Packed NIF has trailing data")
    context = table.ctx
    if (
        detect_profile(context.version, context.user_version, context.bs_version)
        != GameProfile.STARFIELD
    ):
        raise ValueError("Packed import currently supports Starfield NIFs only")
    reachable = compute_world_transforms(table)
    geometry_count = 0
    for block_index, block in enumerate(table.blocks):
        if block_index not in reachable or not isinstance(block, BSGeometry):
            continue
        geometry_count += 1
        if not block.flags & 512:
            for ref in bsgeometry_mesh_refs(block):
                if ref.has_mesh and ref.mesh_path:
                    candidates = mesh_path_candidates(asset_path(ref.mesh_path))
                    relative = next((path for path in candidates if path in index), None)
                    if relative is None:
                        raise ValueError("Missing packed dependency; tried: " + ", ".join(candidates))
                    require(relative)
        material_path = find_starfield_material_path(block, table) if import_materials else ""
        if material_path:
            material = decode_starfield_material(json.loads(require(material_path)))
            for texture in material.textures.values():
                require(texture)
    if not geometry_count:
        raise ValueError("Selected packed NIF has no reachable BSGeometry")
    for relative, payload in payloads.items():
        target = (root / relative).resolve()
        if not target.is_relative_to(root):
            raise ValueError("Asset destination escapes staging root")
        target.parent.mkdir(parents=True, exist_ok=True)
        with atomic_binary_writer(target, overwrite=False) as output:
            output.write(payload)
    return root / name
