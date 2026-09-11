# nif.xml: Vendored Schema Snapshot

## Source

- Repository: [niftools/nifxml](https://github.com/niftools/nifxml)
- Branch: `develop`
- Commit: `292bb9403cbf4052c58d66e80906b6bde1700779`
- Commit date: 2024-09-15
- Retrieved: 2026-04-19
- Source URL: https://raw.githubusercontent.com/niftools/nifxml/292bb9403cbf4052c58d66e80906b6bde1700779/nif.xml
- File size: 570454 bytes
- SHA-256: `752C79786CEB217641FD7E94BE4033898C97E9AA38025BF05F2CBEE9CFFBBF0D`

## Why vendored

NifBlend is standalone: we do not depend on any niftools or cobra-tools toolchain at
build or runtime. `nif.xml` is the canonical NIF binary-format schema and is treated
here as a frozen GPL-3.0 data snapshot. Our own codegen
([`tools/codegen/`](../../tools/codegen/), dev-time only) consumes
[`nifblend/schema/nif.xml`](../../nifblend/schema/nif.xml) to emit the typed Python
classes under [`nifblend/format/generated/`](../../nifblend/format/generated/).

## License

`nif.xml` is GPL-3.0. Generated code derived from it inherits GPL-3.0, which matches
the repository's [`LICENSE`](../../LICENSE).

## Local Codegen Corrections

The snapshot and its hash above remain unchanged. Verified wire-type and layout
corrections are applied by [emit.py](../../tools/codegen/emit.py), not patched into
the XML or generated Python. Re-evaluate these corrections when updating the
upstream schema.

- `NiBoolInterpolator.Value`: the snapshot declares `bool` with `default="2"`.
	Ordinary boolean decoding loses that sentinel. Pinned nifly commit
	`f445ebc2e6ace115bbc2de56c70c3562914c5c15` declares the standalone pose as
	`uint8_t` in
	[Animation.hpp](https://github.com/ousnius/nifly/blob/f445ebc2e6ace115bbc2de56c70c3562914c5c15/include/Animation.hpp)
	and serializes it before the data reference in
	[Animation.cpp](https://github.com/ousnius/nifly/blob/f445ebc2e6ace115bbc2de56c70c3562914c5c15/src/Animation.cpp).
	Codegen treats this exact field as `byte`, including inherited use, and leaves
	all ordinary bool fields unchanged. Independent fixtures preserve 0/1/2/255
	and the following signed reference. Tests also verify that the parsed schema
	is not mutated. This corrects serialization, not constructor defaults or
	animation evaluation. See
	[raw-byte regression tests](../../nifblend/tests/test_bool_animation_blocks.py).

- `Matrix33`: the snapshot declares fields in column-major order, but NifBlend's
	named `m12` access means row 1, column 2. Independently decoding the deep-graph
	Skyrim SE fixture with PyNifly V28.2's native `NiflyDLL.dll` showed that every
	scene-node rotation was transposed while translations matched exactly. The
	release's [Blender conversion](https://github.com/BadDogSkyrim/PyNifly/blob/V28.2/io_scene_nifly/blender_defs.py)
	uses its returned matrix rows directly. `_emit_struct` now orders only
	`Matrix33` wire fields as `m11,m12,m13,m21,m22,m23,m31,m32,m33`, preserving the
	schema and dataclass constructor order. Its generated description reflects
	this correction; `Matrix34` and other structs are unchanged. Independent raw
	read/write and child-placement tests cover the named-field convention rather
	than trusting a self-round-trip. The same correction applies to node, shape,
	and skin transforms. The former column-major native bounds reference was also
	incorrect and is superseded by this evidence. See
	[raw matrix and child-placement tests](../../nifblend/tests/test_matrix33_layout.py)
	and [native bounds limits](../format/SSE_VERTEX_LAYOUT.md#verification).

- `BSGeometry.Meshes`, `BSMeshArray.Mesh` and `BSMesh.Mesh Path`: propagate
	geometry Flags through the generated argument stack and select embedded
	storage when bit 512 is set. In that branch, the mesh header is followed by
	the existing Starfield v1/v2 mesh payload instead of a SizedString path.
	The emitter adds `BSMesh.mesh_data` and checks outer vertex/index counts
	against the embedded arrays on read/write. Context restoration is tested
	on both paths and on invalid counts. Independent synthetic wire records and
	the user's BS173 MA40 magazine establish this bounded layout; broader embedded
	version/export compatibility is not certified. `BSConnectPoint::Children`
	is added as a whitelist seed using its existing schema fields unchanged.
	See [embedded wire tests](../../nifblend/tests/test_starfield_embedded.py) and
	[MA40 preview evidence and limits](../format/UPSTREAM_STARFIELD.md#verification).

## Additional Metadata Coverage

`NiIntegersExtraData` and `BSClothExtraData` are whitelist additions, not local
layout corrections. Their existing schema definitions generate unchanged:
unsigned integer arrays include the inherited name index, while cloth inherits
the `BSExtraData` name exclusion and contains a counted opaque byte array.
Independent raw read/write/truncation cases cover BS130/155/172/173/175. The
local BS172/173 alien package strictly parses 67 integer-array records and 17
cloth records across 77 complete NIFs. This establishes parsing, not cloth
simulation or preservation through Blender scene export. See
[metadata regressions](../../nifblend/tests/test_starfield_metadata.py) and
[packed geometry evidence](../format/UPSTREAM_STARFIELD.md#verification).

## Generation Contracts

Keep corrections in the generator and regenerate; do not hand-edit the frozen
schema or generated output to fix a local layout. Add block seeds to the
[whitelist](../../tools/codegen/whitelist.py) and let dependency closure select
their field, template and ancestor types. Generated schema ancestry is flattened,
not Python inheritance. `onlyT` and `excludeT` filter fields against the full
schema ancestor chain before emission; a default Python attribute does not prove
the field is serialized for the current type/version. See
[type-filter tests](../../tools/codegen/tests/test_type_filters.py).

[cond_compiler.py](../../tools/codegen/cond_compiler.py) must preserve schema
operator precedence: unary `!` applies to one operand/group and `!=` remains one
token. A `CODEGEN-TODO` guard signals an unsupported layout, not an absent field.
Pair compiler tests with independently packed payloads, exact following-record
boundaries, empty/populated arrays, signed/null references and truncated input.
Restore nested template/argument context after success and failure. Serialization
coverage alone does not establish Blender playback, simulation or scene export.

Generated bitfields retain unnamed bits in masked, keyword-only `_unknown_bits`.
Reads, writes, integer conversion, named-member edits and `dataclasses.replace`
must preserve them without changing positional constructor compatibility. See
[bitfield tests](../../tools/codegen/tests/test_bitfield_preservation.py).
Escape schema descriptions through the emitter's shared literal helper; preserve
backslashes and quotes, including terminal quotes and Windows paths, as checked
by [docstring tests](../../tools/codegen/tests/test_docstrings.py).

`stopcond` runs after the owning class's inherited fields and applies to its
descendants. At BS 155 and later, shader `Name` checks resolved string contents,
not wrapper truthiness or a numeric index. The reader supplies raw header bytes
in `ReadContext.strings`; `write_nif` refreshes that table before serializing
blocks. Low-level generated calls need equivalent context. Null/empty names
retain inline bodies, and invalid indices fail rather than guessing a layout.
Keep independent following-block/footer checks and older-version controls in
[shader regressions](../../nifblend/tests/test_shader_stop_conditions.py) and
[generator tests](../../tools/codegen/tests/test_stop_conditions.py).

## Updating

1. Pick a new upstream commit, fetch the raw XML, and replace [`nifblend/schema/nif.xml`](../../nifblend/schema/nif.xml).
2. Update the commit, date, file size, and SHA-256 above.
3. Re-run `python -m tools.codegen --schema nifblend/schema/nif.xml --out nifblend/format/generated/`.
4. Review the diff in [`nifblend/format/generated/`](../../nifblend/format/generated/), run `pytest -c tests/pytest.ini`, commit.
