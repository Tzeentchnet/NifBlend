"""Phase 9e: thin Starfield ``.mat`` JSON manifest reader.

Returns a :class:`~nifblend.bridge.material_in.MaterialData` so the
existing :func:`material_data_to_blender` graph builder is reused
unchanged. Unknown JSON keys are preserved verbatim on
:attr:`MaterialData.starfield_extras` (a free-form dict) so a future
export round-trip can re-emit them; the bridge does not interpret them.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from copy import deepcopy
from pathlib import Path
from typing import Any

from ..external_assets import ExternalAssetResolver
from ..material_in import MaterialData

__all__ = [
    "StarfieldMaterialError",
    "decode_starfield_material",
    "load_starfield_material",
    "starfield_material_textures",
]


class StarfieldMaterialError(RuntimeError):
    """Raised when a Starfield ``.mat`` cannot be parsed or resolved."""


# Map Starfield-side texture-channel labels to the existing NifBlend
# slot names so the Principled-BSDF graph builder picks them up. Unknown
# channel labels are preserved verbatim in ``MaterialData.textures`` —
# they round-trip even though the existing graph builder ignores them.
_TEXTURE_CHANNEL_TO_SLOT: dict[str, str] = {
    "BaseColor": "diffuse",
    "Diffuse": "diffuse",
    "Albedo": "diffuse",
    "Normal": "normal",
    "Roughness": "roughness",
    "Metallic": "metallic",
    "Metalness": "metallic",
    "Emissive": "glow",
    "Emission": "glow",
    "Height": "height",
    "Parallax": "height",
}


def _color3(value: Any, default: tuple[float, float, float]) -> tuple[float, float, float]:
    if value is None:
        return default
    if not isinstance(value, (list, tuple)) or len(value) < 3:
        raise StarfieldMaterialError("Material color must contain at least three numbers")
    return (
        _float(value[0], default[0]),
        _float(value[1], default[1]),
        _float(value[2], default[2]),
    )


def _color4(
    value: Any, default: tuple[float, float, float, float]
) -> tuple[float, float, float, float]:
    if value is None:
        return default
    rgb = _color3(value, default[:3])
    alpha = _float(value[3], default[3]) if len(value) >= 4 else default[3]
    return (*rgb, alpha)


def _float(value: Any, default: float) -> float:
    if value is None:
        return default
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise StarfieldMaterialError("Material values must be finite numbers") from exc
    if not math.isfinite(number):
        raise StarfieldMaterialError("Material values must be finite numbers")
    return number


def _value(payload: dict[str, Any], *keys: str) -> Any:
    return next((payload[key] for key in keys if key in payload), None)


def _decode_object_graph(payload: dict[str, Any], name: str | None) -> MaterialData:
    objects = payload.get("Objects")
    if payload.get("Version") != 1 or not isinstance(objects, list) or not objects:
        raise StarfieldMaterialError("Unsupported or empty Starfield material object graph")
    if not all(isinstance(item, dict) for item in objects):
        raise StarfieldMaterialError("Material objects must be dictionaries")
    by_id = {}
    for item in objects:
        identifier = item.get("ID")
        if identifier is not None:
            if not isinstance(identifier, str) or not identifier or identifier in by_id:
                raise StarfieldMaterialError("Invalid or duplicate material object ID")
            by_id[identifier] = item

    def components(item, allowed):
        result = {}
        entries = item.get("Components", [])
        if not isinstance(entries, list):
            raise StarfieldMaterialError("Material components must be an array")
        for component in entries:
            if not isinstance(component, dict) or not isinstance(component.get("Data"), dict):
                raise StarfieldMaterialError("Invalid material component")
            kind, index = component.get("Type"), component.get("Index", 0)
            if (
                not isinstance(kind, str)
                or kind not in allowed
                or type(index) is not int
                or (kind, index) in result
            ):
                raise StarfieldMaterialError(f"Unsupported or duplicate material component: {kind}")
            result[kind, index] = component["Data"]
        return result

    def linked(source, kind):
        links = [value for (component, _), value in source.items() if component == kind]
        if len(links) != 1 or (kind, 0) not in source:
            raise StarfieldMaterialError(
                f"Expected one index-zero {kind}; multilayer materials are unsupported"
            )
        identifier = links[0].get("ID")
        if not isinstance(identifier, str) or identifier not in by_id:
            raise StarfieldMaterialError(f"Unresolved material graph reference: {identifier!r}")
        return by_id[identifier]

    root = objects[0]
    parent = str(root.get("Parent", "")).replace("\\", "/").lower().removeprefix("data/")
    if parent != "materials/layered/shadermodels/1layerstandard.mat":
        raise StarfieldMaterialError(
            "Only the single-layer standard Starfield material graph is supported"
        )
    root_components = components(root, {"BSComponentDB::CTName", "BSMaterial::LayerID"})
    layer = linked(root_components, "BSMaterial::LayerID")
    layer_components = components(layer, {"BSMaterial::MaterialID", "BSMaterial::UVStreamID"})
    uv_stream = linked(layer_components, "BSMaterial::UVStreamID")
    components(uv_stream, set())
    material = linked(layer_components, "BSMaterial::MaterialID")
    material_components = components(material, {"BSMaterial::TextureSetID"})
    texture_set = linked(material_components, "BSMaterial::TextureSetID")
    texture_components = components(
        texture_set, {"BSMaterial::MRTextureFile", "BSMaterial::MipBiasSetting"}
    )
    slots = {0: "diffuse", 1: "normal", 3: "roughness", 4: "metallic"}
    textures = {}
    for (kind, index), values in texture_components.items():
        if kind != "BSMaterial::MRTextureFile":
            continue
        if index not in slots:
            raise StarfieldMaterialError(f"Unsupported Starfield texture channel {index}")
        path = values.get("FileName")
        if not isinstance(path, str):
            raise StarfieldMaterialError("Texture filename must be a string")
        path = path.replace("\\", "/").lower().removeprefix("data/")
        if (
            not path.startswith("textures/")
            or any(part in ("", ".", "..") for part in path.split("/"))
            or ":" in path
        ):
            raise StarfieldMaterialError(f"Unsafe texture path: {path!r}")
        textures[slots[index]] = path
    if not textures:
        raise StarfieldMaterialError("Material graph has no explicit textures")
    material_name = root_components.get(("BSComponentDB::CTName", 0), {}).get("Name")
    data = MaterialData(
        name=name or str(material_name or "StarfieldMaterial"), origin="StarfieldMaterial"
    )
    data.base_color = (1.0, 1.0, 1.0, 1.0)
    data.specular_strength = 0.0
    data.smoothness = 0.5
    data.textures = textures
    data.starfield_extras = deepcopy(payload)
    data.starfield_extras["import_warnings"] = [
        "Single-layer texture preview: external material parent parameters are not evaluated"
    ]
    return data


def decode_starfield_material(payload: dict[str, Any], *, name: str | None = None) -> MaterialData:
    """Decode a parsed JSON dict into a :class:`MaterialData`.

    The dict is the structure documented in
    :doc:`UPSTREAM_STARFIELD <UPSTREAM_STARFIELD>`. Missing keys fall
    back to neutral defaults; the returned ``origin`` is always
    ``"StarfieldMaterial"`` so the export side (deferred to v2) can
    dispatch on it.
    """
    if not isinstance(payload, dict):
        raise StarfieldMaterialError(
            f"expected JSON object at the document root, got {type(payload).__name__}"
        )
    if "Objects" in payload:
        return _decode_object_graph(payload, name)

    resolved_name = (
        name
        if name is not None
        else str(payload.get("Name") or payload.get("name") or "StarfieldMaterial")
    )

    data = MaterialData(name=resolved_name, origin="StarfieldMaterial")
    data.base_color = _color4(
        _value(payload, "BaseColor", "base_color"),
        (1.0, 1.0, 1.0, 1.0),
    )
    data.emissive_color = _color3(
        _value(payload, "EmissiveColor", "emissive_color"),
        (0.0, 0.0, 0.0),
    )
    data.emissive_multiple = _float(
        _value(payload, "EmissiveIntensity", "emissive_intensity"),
        0.0,
    )
    # Starfield reports roughness in [0, 1]; smoothness = 1 - roughness for
    # the existing Principled-BSDF graph that keys on smoothness.
    roughness = _float(_value(payload, "Roughness", "roughness"), 0.5)
    data.smoothness = max(0.0, min(1.0, 1.0 - roughness))
    data.specular_strength = _float(
        _value(payload, "Metalness", "Metallic", "metallic"),
        0.0,
    )

    textures = _value(payload, "Textures", "textures") or {}
    if isinstance(textures, dict):
        for channel, path in textures.items():
            if not isinstance(path, str) or not path:
                continue
            slot = _TEXTURE_CHANNEL_TO_SLOT.get(channel, channel.lower())
            data.textures[slot] = path

    data.starfield_extras = {
        k: v
        for k, v in payload.items()
        if k
        not in {
            "Name",
            "name",
            "BaseColor",
            "base_color",
            "EmissiveColor",
            "emissive_color",
            "EmissiveIntensity",
            "emissive_intensity",
            "Roughness",
            "roughness",
            "Metalness",
            "Metallic",
            "metallic",
            "Textures",
            "textures",
        }
    }
    return data


def get_starfield_extras(data: MaterialData) -> dict[str, Any]:
    """Return the round-trip extras dict captured for ``data`` (or empty)."""
    return data.starfield_extras


def load_starfield_material(
    rel_path: str,
    *,
    resolver: ExternalAssetResolver,
    name: str | None = None,
) -> MaterialData:
    """Resolve and parse a Starfield ``.mat`` JSON manifest.

    Raises :class:`StarfieldMaterialError` on any resolution / parse /
    decode failure. Successful loads always return a populated
    :class:`MaterialData` whose ``origin`` is ``"StarfieldMaterial"``.
    """
    if not rel_path:
        raise StarfieldMaterialError("empty material path")
    abs_path = resolver.resolve_material(rel_path)
    if abs_path is None:
        raise StarfieldMaterialError(f"unresolved material path: {rel_path!r}")
    try:
        with Path(abs_path).open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise StarfieldMaterialError(f"failed to read {abs_path}: {exc}") from exc
    return decode_starfield_material(payload, name=name or Path(rel_path).stem)


def starfield_material_textures(data: MaterialData) -> Iterable[tuple[str, str]]:
    """Yield ``(slot, path)`` pairs for every populated texture slot."""
    yield from data.textures.items()
