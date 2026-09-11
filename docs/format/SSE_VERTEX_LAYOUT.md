# SSE Vertex Layout Evidence

Verified on 2026-09-07 for the `BSTriShape` builder in
[mesh_out.py](../../nifblend/bridge/mesh_out.py) and ordinary skinned SSE export
through [armature_out.py](../../nifblend/bridge/armature_out.py). This documents
bounded layout repairs, not a general game-compatibility certification.

Matrix wire interpretation was corrected on 2026-09-08 after executing an
independent PyNifly DLL comparison. The current row-major rules below supersede
the earlier column-major assumption; previous self-round-trip checks did not
validate external rotation orientation. See
[Matrix33 regression tests](../../nifblend/tests/test_matrix33_layout.py) and
[correction provenance](../schema/UPSTREAM.md#local-codegen-corrections).

## Sources

- Local [nif.xml](../../nifblend/schema/nif.xml): `BSVertexDesc`,
  `BSVertexDataSSE`, `BSTriShape`, `NiSkinPartition`, `SkinPartition`,
  `BoneData`, and `Matrix33` (whose wire order needs a local generator correction).
  The schema pin is documented in
  [schema/UPSTREAM.md](../schema/UPSTREAM.md).
- Independent implementation: ousnius/nifly, commit
  `f445ebc2e6ace115bbc2de56c70c3562914c5c15`,
  [Geometry.cpp](https://github.com/ousnius/nifly/blob/f445ebc2e6ace115bbc2de56c70c3562914c5c15/src/Geometry.cpp),
  `BSTriShape::Sync`, `BSTriShape::CalcDataSizes`, and `BSTriShape::Create`.
  Also [Skin.cpp](https://github.com/ousnius/nifly/blob/f445ebc2e6ace115bbc2de56c70c3562914c5c15/src/Skin.cpp),
  `NiSkinPartition::Sync`, `PrepareTrueTriangles`, and `PrepareVertexMapsAndTriangles`.
  `NiSkinData::Sync` confirms the transform, sphere, count, and weight field order;
  [Skin.hpp](https://github.com/ousnius/nifly/blob/f445ebc2e6ace115bbc2de56c70c3562914c5c15/include/Skin.hpp)
  names the per-bone transform as skin-to-bone. This establishes storage and
  transform conventions, not an exact match to an upstream sphere-building algorithm.
  [NifFile.cpp](https://github.com/ousnius/nifly/blob/f445ebc2e6ace115bbc2de56c70c3562914c5c15/src/NifFile.cpp),
  `GetNodeTransformToGlobal`, `CalcShapeTransformGlobalToSkin`,
  `GetShapeTransformGlobalToSkin`, and `GetShapeTransformSkinToBone` establish
  the global-to-skin and skin-to-bone transform convention used below.
  These were inspected for format rules; no upstream source or binaries were
  vendored. The referenced files identify nifly as GPLv3. This inspection is
  not blanket license clearance for other components or redistribution.

## Verified Rules

SSE uses BS stream version 100. Position data occupies four 32-bit words:
three float coordinates followed by bitangent X or unused padding. The
`Full_Precision` attribute flag does not select half-width SSE shape positions.
The generic `BSVertexData` layout used by other versions has different rules;
it must not be substituted solely because the field names look similar.

| Field | Bytes | Presence |
| --- | ---: | --- |
| Position and fourth component | 16 | Always in this builder |
| UV1 | 4 | UV attribute |
| Normal and bitangent Y | 4 | Normal attribute |
| Tangent and bitangent Z | 4 | Normal and tangent attributes |
| RGBA colors | 4 | Color attribute |
| Four half-float weights and four byte bone indices | 12 | Skin attribute |

Descriptor stride and optional-field offsets are stored in four-byte units.
Absent fields have zero offsets. For inline shape geometry, `data_size` is
`vertex_count * stride_bytes + triangle_count * 6`; block headers, cross-references,
and the optional particle-data section are excluded. An empty shape has zero
payload size. Vertex and triangle counts each fit an unsigned 16-bit field in
this SSE layout. The builder rejects overflow instead of truncating geometry.

### Ordinary Skinned Shapes

The export orchestrator links `NiSkinInstance.skin_partition` to a
`NiSkinPartition` containing the shared vertex records. The ordinary `BSTriShape`
keeps its descriptor, bounds, and skin reference, but writes zero inline vertex
count, triangle count, and `data_size`, with empty inline arrays.

The partition block's `vertex_size` is the descriptor stride in bytes;
`data_size` is only `vertex_count * vertex_size`, without triangle bytes.
Each partition has a vertex map, a palette of at most 80 bones, and four weights
and local palette indices per mapped vertex. Both triangle lists use global
shared-buffer indices for SSE, not local vertex-map indices. Shared vertex
bone indices address the skin instance's palette and must fit a byte.

The pinned partition writer, unlike its SSE shape writer, consults the precision
flag when choosing position widths. NifBlend's SSE partition helper therefore
requires the full-precision flag, which the export orchestrator sets. Dynamic
shapes are not covered by this workflow.

Export prunes to the strongest four influences and passes that normalized result
to the shared buffer, per-partition weights, and `NiSkinData`. All three
use that result; packed vertex weights are subsequently quantized to half-floats.
The generic partition wrapper now retains two-dimensional weight/index rows,
as required by the generated writer. Import resolves the shared buffer for both
geometry and skin when a BS version 100 shape has no inline records. Existing
inline and other-version decode paths are retained.

### Import Layout Contracts

The shared-buffer resolver accepts both `NiSkinInstance` and
`BSDismemberSkinInstance`. Generated classes flatten schema inheritance; geometry
and material dispatch explicitly handle `BSTriShape`, `BSSubIndexTriShape` and
`BSDynamicTriShape`. Do not rely on Python parent-class checks for these types.

Dynamic import takes position XYZ and bitangent X from the separate Vector4
array, preserving the other inline or partitioned attributes without mutating
source records. Its count must match the declared vertices and attribute rows;
its byte size must be 16 times that count. Native source-position agreement is
not segment/dismember metadata or posed-deformation acceptance.

Armature traversal and palette naming use `armature_in.is_armature_node` for
both `NiNode` and `BSFadeNode`. The latter adds no wire fields; independent
[generated import tests](../../nifblend/tests/test_generated_imports.py) compare
payloads and read boundaries at BS versions 83, 100 and 130. Parsing fade nodes
does not implement fade rendering or broader collision behavior.

### Skin Bind Transforms

For unstamped Blender bones, export reads `Bone.matrix_local` and converts child
matrices to parent-relative transforms. Previously it replaced these matrices
with identity. Imported local NIF matrices retain precedence when
`nifblend.has_bind_matrix` is true, preserving the existing metadata contract.
Editing a stamped Blender rest bone does not automatically replace that saved
NIF matrix; automatic rebinding remains separate work.

The armature object's world matrix is composed into the exported root bone.
Meshes attached to that hierarchy are placed relative to the root using their
actual world matrices, including object parents and parent inverses. The skin
data is derived from the same exported global rest hierarchy:

```text
global_to_skin = inverse(mesh_to_global)
skin_to_bone = inverse(bone_to_global) @ mesh_to_global
global_to_skin @ bone_to_global @ skin_to_bone = identity
```

`NiSkinData.skin_transform` stores the first transform and each bone entry stores
the second. The low-level builder still permits omitted transforms for callers
assembling unbound data; the SSE export operator now supplies them explicitly.
Import aligns edit-bone roll to the stored world Z axis as well as placing the
head/tail along the world Y axis, preserving the full rigid rest orientation.

This armature export path requires one root bone and finite affine matrices with
positive uniform scale. It rejects singular/near-zero scale, reflections,
nonuniform scale, and shear instead of writing invalid bind rotations. Multiple
roots are rejected rather than leaving bones outside the referenced skeleton.
These restrictions do not repair the separate rigid-mesh export transform path.

### Per-Bone Bounds

The SSE operator supplies mesh-local positions to `build_ni_skin_data` after
four-influence pruning. For each bone, positive retained influences select whole
vertex positions, without multiplying positions by their weight. The serialized
skin-to-bone transform maps those positions into bone-local coordinates. The
builder encloses their axis-aligned box in a sphere, following the local
`BoneData` schema note rather than fitting a minimum-volume sphere.

Rotation, translation, and scale are separately rounded to their serialized
float32 values before evaluating points in float64. Combining rotation and scale
in float32 first introduced another rounding step that underbounded singleton
fixtures. The center is the box midpoint rounded to float32; the radius is the
distance to the farthest box corner from that rounded center, rounded upward
to float32 when needed. Even a singleton may require a small nonzero radius
when its transformed location is not exactly representable as the stored center.

Empty or fully pruned bone slots retain zero bounds without changing palette
indices. Low-level callers that omit `positions` retain legacy zero bounds.
Nonfinite/malformed positions, invalid vertex references, and bounds that cannot
be represented by finite float32 values are rejected. Registered export preserves
existing destinations on these failures.

## Verification

[test_mesh_out_layout.py](../../nifblend/tests/test_mesh_out_layout.py) compares
record and block bytes with Python `struct` expectations across 64 combinations
of optional attributes and precision flags. It checks descriptor packing,
offsets, exact sizes, empty/vertex-only shapes, 65,535/65,536 count boundaries,
array dimensions, triangle references, and byte-sized bone indices. Its packed
skin cases validate record widths only, not an SSE skin partition workflow.
The existing [test_mesh_out.py](../../nifblend/tests/test_mesh_out.py) also checks
binary round-trips with the precision flag both set and unset.

[test_sse_skin_layout.py](../../nifblend/tests/test_sse_skin_layout.py) independently
packs a partition with a non-identity vertex map and different global/local bone
indices. It also tests an 81-bone mesh split across two partitions, shared-buffer
reconstruction, invalid partition references, precision gating, and classic
partition row serialization. Operator tests cover consistent influence pruning,
the 255/256 bone-index boundary, and serialized geometry/weight reimport.

[check_extension.py](../../scripts/check_extension.py) builds and installs the
extension in isolated Blender profiles. Its static triangle includes UVs,
POINT colors, and positions above half-float range. Both registered single-file
and batch exports match the expected 28-byte stride and 90-byte payload in
background and GUI Blender 5.1.1. The raw block comparison does not decode the
geometry through NifBlend's generated reader.

Its skinned fixture uses an identity-bind root bone and a triangle with a 32-byte
stride and 96-byte shared buffer. Single and batch exports match independently
packed partition bytes and an empty shape tail. Registered import restores the
positions, face, groups, and armature modifier. Rest and translated-root evaluated
vertices match the source with zero measured error in background and GUI Blender
5.1.1. This is a bounded native self-round-trip, not arbitrary skinning acceptance.

The non-identity bind fixture has two bones with roll, four vertices with blended
weights, transformed mesh and armature objects, and mesh scale 1.5. Both single
and batch exports preserve the global rest matrices. Applying serialized inverse
binds and packed weights to Blender's posed bone matrices matches evaluated mesh
vertices at three poses within `8.344650268554688e-7`. Reimported rest orientations
and translated/rotated bone poses match within `6.198883056640625e-6`. Background
and GUI Blender 5.1.1 produced the same errors. This independently evaluates the
serialized skin transforms with NumPy, but is not an external NIF consumer test.

The same fixture now decodes each `NiSkinData` bone's transform, sphere, and
weighted vertex list directly with `struct`, interpreting rotation values in
row-major order. For both single and batch exports, stored spheres enclose every corner
of the influenced vertices' bone-local boxes. Transforming the spheres with the
native posed bones also encloses the corresponding vertex contributions at all
three poses, checked against the original Blender rest matrices with `3e-5`
tolerance. The corrected row-major check passes in background Blender 5.1.1;
the earlier GUI run used the mistaken column-major oracle and is not current
wire-orientation acceptance. This verifies serialized bounds and their
coordinate-space behavior, not game-engine visibility or culling.

Unit tests additionally cover stamped/authored bones, armature discovery through
parenting/modifiers, non-identity uniform scales, invalid matrices, palette-length
checks, and preservation of existing destinations when bind export is rejected.
Bounds tests cover positive-weight filtering, empty/pruned bones, box corners
beyond the input points, singleton/repeated points, tiny and large coordinates,
float32 center/radius and separate-TRS rounding, invalid references, and safe
rejection of nonfinite positions or overflowing radii. These are bounded recorded
checks, not a fresh validation run or a release-wide compatibility claim.

## Remaining Limits

- No independent consumer executable has tested NifBlend's exports, and no game
  engine was run. The later PyNifly DLL comparison validates a source-file import,
  not complete game-ready output. Blender 5.0 remains unverified.
- Dismember/body partitions, skin-related shader state, game-engine culling,
  and general game skinning acceptance remain separate work.
- Native deformation acceptance uses unit armature scale. Scaled rest hierarchies,
  constraints, alternate bone-inheritance modes, and edited imported bind metadata
  need separate acceptance; the matrix identities alone do not establish it.
- Rigid-mesh parent transforms/nonuniform scale, UV seams, split normals, multiple material
  slots, and batch/cell import parity remain separate correctness work.
- Other game versions, dynamic vertex data, UV2, eye/landscape data, and particle
  payload generation are not implemented by this SSE builder.
