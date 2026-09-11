# Starfield `.mesh` Format: Reference And Binary Layout

> **Reference attribution.** The original notes referenced
> [`SesamePaste233/StarfieldMeshConverter`](https://github.com/SesamePaste233/StarfieldMeshConverter)
> (SGB). Subsequent mesh corrections used public nifly source inspection and
> executed comparisons as recorded below. No formal clean-room process or
> official Bethesda format specification is claimed. The experimental JSON
> flat material adapter is not evidence of the game's `.mat` wire format.
> The bounded real object-graph preview below is a separate, fixture-backed path.

The mesh layout below supersedes the original Phase 9 notes. It was checked
against [nifly Geometry.cpp](https://github.com/ousnius/nifly/blob/f445ebc2e6ace115bbc2de56c70c3562914c5c15/src/Geometry.cpp),
[Geometry.hpp](https://github.com/ousnius/nifly/blob/f445ebc2e6ace115bbc2de56c70c3562914c5c15/include/Geometry.hpp)
and [BasicTypes.hpp](https://github.com/ousnius/nifly/blob/f445ebc2e6ace115bbc2de56c70c3562914c5c15/include/BasicTypes.hpp),
independent synthetic wire records and an executed PyNifly V28.2 DLL comparison.
See [wire regressions](../../nifblend/tests/test_starfield_wire.py) and
[verification and limits](#verification).

## Asset extraction (end-user workflow)

Vanilla Starfield ships geometry inside `meshes01.ba2` / `meshes02.ba2`.
The existing loose-file workflow uses a BA2 tool (BSA Browser, Bethesda Archive
Extractor, or B.A.E.) to extract dependencies before resolving them. The new
**Import Starfield BA2** route stages one explicitly named NIF and its supported
direct dependencies from selected version 2 archives. The MA40 magazine below
is the first verified packed textured case, not general vanilla archive support.

The supplied alien package uses this extracted layout:

```
<assets-root>/
  meshes/<...>/<name>.nif
  geometries/<...>/<name>.mesh
  materials/<...>/<name>.mat
  textures/<...>/<name>.dds       # format support depends on the decoder
```

Configure `<assets-root>` as the `Starfield Data` root in NifBlend's
preferences. The [`ExternalAssetResolver`](../../nifblend/bridge/external_assets.py)
walks paths under that root using the same case-insensitive +
fuzzy-fallback strategy as [`resolve_texture_path`](../../nifblend/bridge/textures.py).
Mesh lookup tries the reference as written, appends `.mesh` when extensionless,
then tries the `geometries/` namespace without duplicating an existing prefix.
Explicit paths, including previously supported `meshes/.../*.mesh` layouts,
retain precedence. Packed staging uses the same candidates and rejects unsafe
or absent dependencies; no basename search is introduced.

## `.mesh` V1/V2 Binary Layout

All scalar fields are little-endian. Positions are signed 16-bit at **every**
scale, including 1.0. The public decoder returns metric coordinates:
negative components use `raw / 32768 * scale`, nonnegative components use
`raw / 32767 * scale`. Scale must be finite and positive. The bridge multiplies
by `69.969f` to match nifly's NIF-unit convention; this factor is explicitly
identified as a compatibility convention, not a proof of game world units.

```
u32  version                    // supported: 1 and 2; external fixture: 2
u32  num_indices                // multiple of 3
u16  indices[num_indices]
f32  scale
u32  num_weights_per_vertex      // external fixture: 6
u32  num_positions
i16  positions[num_positions][3]
u32  num_uvs
f16  uvs[num_uvs][2]
u32  num_uvs2
f16  uvs2[num_uvs2][2]
u32  num_colors
u8   colors[num_colors][4]
u32  num_normals
u32  packed_normals[num_normals] // independent X/Y/Z channels, not octahedral
u32  num_tangents
u32  packed_tangents[num_tangents]
u32  num_weights                // total influences, not vertex count
pair weights[num_weights]       // each pair: u16 bone_index, u16 weight
u32  num_lods
LOD  lods[num_lods]              // each: u32 index_count, u16 indices[index_count]
u32  num_meshlets
u32  meshlets[num_meshlets][4]    // vertex count/offset, primitive count/offset
u32  num_culldata
f32  culldata[num_culldata][6]    // center XYZ, expansion XYZ
```

Normals and tangents use 10-bit X/Y/Z channels at bit offsets 0, 10 and 20,
decoded as `channel / 511.5 - 1`. The decoder preserves these approximately
unit vectors without renormalizing them. Tangent bits 30-31 map to
`channel / 3 * 2 - 1`; the acquired fixture uses only the endpoints. Skin
weights are divided by 65,535, and 16-bit bone indices remain 16-bit through
the bridge. Nonempty weight counts must equal vertices times influence width.

The decoder checks attribute counts and triangle bounds and consumes counted
LOD, meshlet and culling arrays, rejecting truncation. The acquired file is
consumed completely: 6,616 vertices, 12,132 main triangles, two LOD buffers
(1,492 and 1,008 triangles), 177 meshlets and 177 culling records. Imports use
the main triangle buffer by default. The Starfield panel's **Internal LOD**
selector and **Reload External Mesh** control can materialize either internal
buffer: zero is base geometry, and positive indices select the additional
buffers. Vertex streams and weights remain unmodified. This does not implement
distance-based switching or vertex compaction. See
[internal LOD regressions](../../nifblend/tests/test_starfield_internal_lod.py).

`StarfieldMeshLOD.triangles` holds an independent buffer. The retained
`start_index`/`num_indices` fields allow callers to supply a main-buffer slice
to the codec writer, but no start offset or distance is stored on disk.
The compatibility `distance` field is not serialized. The writer quantizes
geometry and emits retained arrays; arbitrary byte-exact round-trips and
game-ready Starfield exports are not claimed.

Extensionless mesh references are resolved with a `.mesh` fallback. Existing
exact paths take precedence. `SkinAttach` supplies positional bone names when
the skin instance has null node references. Without an explicitly selected
external skeleton the fixture imports named groups only. The approved BodySlide
female skeleton now supplies bounded single-file deformation evidence; real
material dependencies for that skinned fixture remain unavailable. The separate
MA40 embedded fixture below has verified direct texture dependencies.

## Embedded Meshes And BA2

When BSGeometry flag 512 is set, populated BSMesh slots store their mesh
payload immediately after the outer counts/flags, not an external path.
Generator-owned argument propagation selects the existing v1/v2 codec and
validates outer counts. The MA40 BS173 magazine exercises embedded version 2;
the external branch and context restoration have independent wire tests.

The BA2 reader supports version 2 GNRL and 2D DX10 records with raw or zlib
payloads. It checks path safety, duplicate names, payload bounds, decompressed
sizes and complete mip coverage. DX10 textures receive a reconstructed DDS
header; BC1/3/4/5/6/7 size layouts are recognized, but the actual magazine only
certifies DXGI 99, 84 and 80. Version 3/LZ4 and cubemaps are rejected. Resources
are read-only; selected dependencies are staged with exclusive publication and
size limits (256 MiB per asset, 512 MiB per selected model).

Layout reference: fo76utils NifSkope
[`ba2file.cpp`](https://github.com/fo76utils/nifskope/blob/b93328e6c8a71a7edb354781fbdab27c7d3a097c/libfo76utils/src/ba2file.cpp).
No runtime NifSkope dependency is added. This is not a complete archive browser
or game asset index. Canonical external `geometries/` lookup is verified with
the local alien package; [verification](#verification) separates strict parsing,
staging and actual native imports. External outer counts frequently disagree with
the actual sidecars, so the embedded count-equality rule is not applied there.
See [mesh path regressions](../../nifblend/tests/test_starfield_mesh_paths.py) and
[packed import regressions](../../nifblend/tests/test_starfield_packed_import.py).

## Single-Layer Material Preview

The MA40 magazine's real Version 1 Objects/Components graph is supported only
for the `1LayerStandard.mat` root parent. Object IDs resolve LayerID,
MaterialID, TextureSetID and a component-free UVStreamID. Texture indices 0,
1, 3 and 4 map to color, normal, roughness and metallic; Summary is ignored.
Unknown components, unresolved/duplicate IDs, multilayer graphs and UV
overrides are rejected. The original graph is copied into bridge extras,
not evaluated as a complete shader or persisted through Blender export.

The three direct magazine textures load in Blender 5.1.1. Signed BC5 (DXGI 84)
needs an explicit decoder: clamp signed endpoints to [-127, 127], interpolate
two BC4 channels, reconstruct positive Z, invert green for the V-flipped UV
basis and store a packed Non-Color float image. References are Microsoft's
[BC4/BC5 specification](https://learn.microsoft.com/en-us/windows/win32/direct3d10/d3d10-graphics-programming-guide-resources-block-compression)
and the pinned fork's
[`stf_default.frag`](https://github.com/fo76utils/nifskope/blob/b93328e6c8a71a7edb354781fbdab27c7d3a097c/res/shaders/stf_default.frag).
Native source-basis checks and independently sampled scalar pixels support the
conversion; exact game-shader appearance is not established.

External Parent parameters, inherited UV settings and CDB are not loaded.
Their omission remains a visible warning even when the textured preview
succeeds. The full MA40 weapon additionally lacks external geometry in the
supplied files and uses unsupported multilayer materials. No ESM assembly,
physics or game-ready export follows from this preview.

## Optional External Skeleton

Single-file import accepts a **Starfield Skeleton** NIF path. The approved
BS172 skeleton contains all 38 palette names of the BS175 mesh. Its global
rest matrices agree with the existing PyNifly V28.2 DLL within `3.5762787e-7`.
Global rest times source skin-to-bone bind yields one common alignment, not
the shape's world transform. The bridge requires agreement across the complete
palette within `5e-5`, removes that alignment and converts bone translations
with the same float32 `69.969` factor used for sidecar positions. Source tables
remain unchanged. Only finite rigid unit-scale rest hierarchies are supported.

Each skinned shape receives an aligned armature shared by its external LODs.
Rig and meshes have the same source world placement. Background/GUI Blender
5.1.1 checks the real 117-bone rig through three poses, posed reloads and
save/reopen, plus a transformed two-LOD derivative and failure rollback.
This does not implement physics, connection points, morphs, retargeting,
folder/cell rig import or game-ready export. See
[skeleton regressions](../../nifblend/tests/test_starfield_skeleton.py) and
[contributor safety contracts](../CONTRIBUTING.md#starfield-skeletons).

## Experimental `.mat` JSON Adapter

The v1.1 [`starfield_material`](../../nifblend/bridge/games/starfield_material.py)
reader accepts the following JSON keys. This adapter was not validated against
an extracted vanilla Starfield material by the external sample tests:

```jsonc
{
  "Type": "Material",
  "Name": "<material name>",
  "BaseColor":   [r, g, b],            // 0..1 floats
  "EmissiveColor": [r, g, b],
  "EmissiveIntensity": <float>,
  "Roughness":   <float>,
  "Metalness":   <float>,
  "Textures": {
    "BaseColor": "textures/<...>.dds",
    "Normal":    "textures/<...>.dds",
    "Roughness": "textures/<...>.dds",
    "Metallic":  "textures/<...>.dds",
    "Emissive":  "textures/<...>.dds"
  }
}
```

Explicit zero values are preserved, and invalid or non-finite numeric values
are rejected. Roughness and metallic texture channels connect to the respective
Principled inputs as Non-Color data. These graph connections were tested with
synthetic JSON and generated images, not a real game material or rendering oracle.

Unknown keys are retained on the owned `MaterialData.starfield_extras` dict,
including across dataclass copies. They are not yet persisted through Blender
or exported. Binary/non-UTF-8 material input produces a material-read error;
it is not supported by this adapter.

## Verification

Recorded external acceptance through 2026-09-10 is bounded to Blender **5.1.1**;
Blender **5.0 remains unverified**. Assets, derivatives and native result files
stay outside Git and release packages. Regressions use independent synthetic
records; the counts below are historical acceptance, not tests rerun for this
documentation update.

- The local alien package has **77 strict complete NIF parses**, including 67
  integer-array and 17 opaque cloth records. **72 geometry-staging successes**
  leave five missing-buffer failures. These are not 72 scene imports.
- **Five actual packed native imports** passed in isolated background Blender:
  a static mask, an outfit and three other weighted models, spanning mesh v1/v2
  and influence widths 0/4/6/7/8. Vertices, indices, V-flipped UVs, palette names
  and weights matched decoded sources. Materials were disabled; named groups
  do not establish a deforming rig. Missing-buffer failure preserved the scene,
  preferences and successful caches and removed the failed cache.
- The real MA40 embedded magazine passed a background textured import with
  1,064 vertices and three direct textures through the bounded
  [single-layer preview](#single-layer-material-preview). This does not certify
  CDB, inherited parameters, multilayer graphs, the full weapon or skinned
  material fidelity. GUI packed-import acceptance is not established here.
- The separate sidecar/skeleton path has background and GUI checks for the
  [optional aligned skeleton](#optional-external-skeleton), reload, internal LOD,
  material failure safety and save/reopen. This evidence does not extend to
  external-skeleton deformation in folder or cell import.

Durable tests cover [mesh wire data](../../nifblend/tests/test_starfield_wire.py),
[embedded payloads](../../nifblend/tests/test_starfield_embedded.py),
[material graphs](../../nifblend/tests/test_starfield_material_graph.py),
[mesh reload](../../nifblend/tests/test_starfield_reload_mesh.py),
[material reload](../../nifblend/tests/test_starfield_reload_material.py),
[folder import](../../nifblend/tests/test_starfield_batch.py) and
[cell import](../../nifblend/tests/test_starfield_cell.py). Pure-Python tests are
not substitutes for native RNA, image-buffer or deformation checks.

## Remaining Limits

- Game-ready Starfield export is not implemented by these import workflows.
- Morph companions and SGB cloth-graph behavior are not implemented; counted
  cloth bytes, connection points and physics records provide parsing only.
- Havok collision and constraints are not materialized as working physics.
- CDB/inherited materials, multilayer preview and broader skin/render fidelity
  need separate implementation and acceptance.

Track active work in [ROADMAP.md](../ROADMAP.md), without inferring a release
commitment or completed behavior from binary decoding.
