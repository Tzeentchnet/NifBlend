# Contributing to NifBlend

Update [CHANGELOG.md](CHANGELOG.md) under `[Unreleased]` for user-visible changes
and keep [ROADMAP.md](ROADMAP.md) current when work lands or scope changes. Describe
outcomes and remaining limits, not a diary of increments or repeated test totals.

## Architecture

- [format/](../nifblend/format/) owns primitives and codecs; generated schema
  records come from the pinned [schema snapshot](schema/UPSTREAM.md).
- [io/](../nifblend/io/) owns file framing, references and binary publication.
- [bridge/](../nifblend/bridge/) converts records and arrays to/from Blender;
  [ops/](../nifblend/ops/) owns operator policy, reporting and rollback.
- [tools/codegen/](../tools/codegen/) is development-only. Do not hand-edit
  generated classes or introduce a runtime `nifgen` dependency. See
  [vendor provenance](vendor/UPSTREAM_NIFGEN.md) for reference and license policy.
- Use package-relative runtime imports, not bare `nifblend` or `nifgen` imports:
  installed extensions run under a `bl_ext.<repository>.<package>` namespace.
  Keep all `bpy`/RNA access on the main thread; worker parsing must remain pure.

## Setup And Checks

From the repository root, use Python 3.11+ and a project virtual environment.
Windows PowerShell setup:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -c tests/pytest.ini
python -m ruff check --config tests/ruff.toml nifblend tools
```

The [CI workflow](../.github/workflows/ci.yml) runs the lint and unit-test gates
on Ubuntu/Python 3.11. The unit suite includes codegen drift via
[test_generated_imports.py](../nifblend/tests/test_generated_imports.py).
Formatting is checked only for touched files during development because the
repository retains older formatter drift. CI does **not** run installed Blender
or game acceptance. Native behavior cannot be certified by stubs or by counting
imported objects.

During implementation, run the narrow relevant tests first. Format only the
files you changed, for example:

```powershell
python -m pytest -c tests/pytest.ini nifblend/tests/test_import_rollback.py
git status --short
python -m ruff format --config tests/ruff.toml nifblend/bridge/import_snapshot.py
python -m ruff format --check --config tests/ruff.toml nifblend/bridge/import_snapshot.py
git status --short
```

Replace the example path with the touched files. Do not run a repository-wide
formatting rewrite as cleanup; preserve unrelated worktree changes.

For a generator change, regenerate and check drift:

```powershell
python -m tools.codegen
python -m tools.codegen --check
python -m pytest -c tests/pytest.ini tools/codegen/tests nifblend/tests/test_generated_imports.py
```

### Optional Native Checks

Run [scripts/check_extension.py](../scripts/check_extension.py) with project
Python for a disposable installed-extension check. It builds a temporary ZIP,
checks the installed namespace, and does not need pytest inside Blender:

```powershell
python scripts/check_extension.py --blender "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
python scripts/check_extension.py --blender "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe" --gui
```

Omitting `--blender` uses executable discovery; GUI mode closes itself. For the
separate source-tree suite, [scripts/run_tests.py](../scripts/run_tests.py) uses
`blender --background --python-exit-code 1 -P scripts/run_tests.py`; that route
requires pytest in Blender's Python and the same isolation precautions below.

**Create isolated directories first**, before launching Blender or setting up
any test install. Set explicit `BLENDER_USER_RESOURCES`, `BLENDER_USER_CONFIG`,
`BLENDER_USER_SCRIPTS` and `BLENDER_USER_DATAFILES`, plus `TEMP`, `TMP` and `TMPDIR`
for recovery/temp files.
Before preference saves, installs or preset writes, assert the directories
exist, `bpy.utils.user_resource('CONFIG')`, `('SCRIPTS')` and `('DATAFILES')` resolve to the
intended locations, and `tempfile.gettempdir()` resolves to the test temp root.
An environment variable pointing at a nonexistent directory is not isolation:
Blender may fall back to the normal profile. Never use that profile for tests.

Use persistent timer stages in GUI checks and yield after saving and reopening
a blend file. Reacquire datablocks after reload; do not save/open/evaluate in one
callback. The installed harness checks registration, native RNA, rollback,
atomic export, Action slots and bounded geometry/skin round-trips.

Recorded core smoke checks passed in background and GUI Blender **5.1.1**.
Later material-flag, fade-node and corrected matrix checks have background-only
evidence. **Blender 5.0 remains unverified**; declared support is not acceptance.
See [SSE verification](format/SSE_VERTEX_LAYOUT.md#verification) and
[Starfield verification](format/UPSTREAM_STARFIELD.md#verification) for their
separate fixture and workflow limits. These checks do not certify game-ready
exports, arbitrary interpolation, constraints or rendering.

## Fixtures And Documentation

Use synthetic, independently packed records for committed tests. Lawfully
obtained game/mod fixtures, extracted dependencies, copied upstream binaries,
derived blends/renders and native result files stay **outside the repository
and release package**. Confirm rights and user approval of the exact file/download
list before acquisition, and obtain separate permission for redistribution.
Do not check vanilla assets into a test-data directory. Record
source revision, hashes, extraction method and evidence limits in external
results without publishing restricted assets.

The root-level ignore rule for `/docs/dev/` reserves optional local working
notes. That directory is not required for contributors, CI or public links and
is not a shared backup. Public documentation must retain essential contracts and
summarize verified outcomes in the existing guides, references and changelog,
not add dated reports. The roadmap is the single living public plan.

## Import Failure Safety

[ImportSnapshot](../nifblend/bridge/import_snapshot.py) snapshots
`bpy.data.user_map()` before construction and rolls back only newly allocated
IDs. Never substitute a global orphan purge: pre-existing unused/fake-user
meshes, materials and images belong to the user. Require Object Mode at entry;
leave a newly created rig's Edit Mode before removal, restore selection/active
object, and report cleanup errors without hiding the original failure.

Single-file and cell construction failures roll back the whole operation.
Batch materialization isolates each file, retaining earlier successful files;
commit its mesh count only after all objects link. Cleanup failure aborts the
batch so the outer snapshot can attempt whole-operation rollback. Keep decode
skip policies distinct from construction failures. No usable geometry means
`CANCELLED`, without an empty collection or a success report. See
[rollback tests](../nifblend/tests/test_import_rollback.py) and the native harness.

Reused images are not disposable. Copy a shared color image before normal/data
conversion, snapshot edited pixels, and explicitly transfer those pixels after
changing the copy's color space. Restoring just the color-space name, or relying
on `Image.copy()` to duplicate dirty buffers, is insufficient. Cover image-name
and resolved-path reuse, generated images and already-Non-Color sharing.

### Geometry And Placement

Use `morrowind_collision_indices` in [mesh_in.py](../nifblend/bridge/mesh_in.py)
to exclude collision child subtrees in both serial and worker decoding. Follow
scene children, not shared geometry-data references; guard cycles/null/invalid
refs. Footer roots need not include block zero. Collision-only input must cancel;
binary Havok, particles, cloth and connection points do not imply simulation.
Report omitted particles, animation, billboards and external shader materials.

Generated ancestry is flattened. Explicitly dispatch dynamic/sub-index shapes;
exercise serialized arrays with dynamic positions different from inline records.
For classic shapes, shader refs apply at version 20.2.0.7 with BS > 34; older
versions use property lists. Cache material builds by shader **and** alpha refs.
See [geometry tests](../nifblend/tests/test_batch_geometry.py),
[collision tests](../nifblend/tests/test_morrowind_collision.py) and
[effect tests](../nifblend/tests/test_import_effects.py).

Keep local mesh coordinates separate from placement. Decoding carries a source
matrix per final mesh; folder import applies it and cells compose
`placement @ source_world`, after optional origin recentering. Shapes outside
the footer-root graph retain identity fallback. Never bake row transforms into
shared mesh data. Blender RNA nested matrix sequences use column order: assign
`world.T.tolist()` or a row-constructed `mathutils.Matrix`. Reduce full-turn CSV
Euler angles before float32 storage. Native checks must compare matrices/world
vertices with combined rotations, negative uniform scale and recentered origins.

Use every cell template: first placement consumes the original; later placements
share or copy its mesh according to instancing mode. Report decode skips once
per source, including cancellations. Verify multiple shapes and repeated rows,
not just single-object fixtures. Cleanup and geometry acceptance do not prove
material/rig parity or engine-side coordinates.

## Schema And SSE Contracts

Follow [schema generation contracts](schema/UPSTREAM.md#generation-contracts)
for seed/type closure, ancestry-based `onlyT`/`excludeT`, condition precedence,
escaped description literals, unknown bit preservation and shader early stops.
Unsupported `CODEGEN-TODO` guards are not proof that fields are absent. Keep
independent raw-byte, truncation and record-boundary tests; a generated-writer
self-round-trip cannot establish external layout correctness. Only generated
code is exempt from Ruff `SIM201`/`SIM202` for literal negated comparisons.

Keep scalar/vector/bool and particle record coverage tied to serialization.
Preserve nonbinary byte poses, manager-controlled versus unmanaged trailers,
interpolation-specific keys and nested context restoration. The alpha-test
controller has no selector; legacy `NiVisData` has count plus time/byte keys,
not an interpolation word. Particle capacity `bs_max_vertices` is not a vertex
array length. Legacy modifier names remain generated `SizedString` records.
See [scalar](../nifblend/tests/test_float_animation_blocks.py),
[vector](../nifblend/tests/test_vector_animation_blocks.py),
[boolean](../nifblend/tests/test_bool_animation_blocks.py) and
[particle](../nifblend/tests/test_particle_animation_blocks.py) regressions.

`Matrix33` wire order is row-major for named row/column access even though schema
declaration and positional constructor order remain column-major. Keep the
emitter correction scoped to that type; see [provenance](schema/UPSTREAM.md#local-codegen-corrections).

The [SSE layout reference](format/SSE_VERTEX_LAYOUT.md) owns the BS100 contracts:
32-bit positions regardless of shape precision flag; four-byte descriptor units;
inline size includes triangles, partition size only vertices; skinned shapes
resolve their shared partition buffer instead of empty inline arrays. Preserve
two-dimensional partition weight/index rows and global triangle indices. Bounds
use positive pruned influences and serialized float32 binds, with outward radius
rounding. Reject invalid arrays/indices, unrepresentable bounds and count overflow
rather than truncate or automatically split oversized shapes.

Bind export uses one global rest hierarchy for nodes, placement and inverse
binds; stamped NIF local matrices take precedence over edited Blender rest data.
Require a single root and finite, positive uniform-scale affine transforms;
reject singular, reflected, nonuniform or sheared binds. Native acceptance does
not cover scaled rest hierarchies or fix the separate rigid-mesh transform path,
UV seams, split normals, multiple material slots or game-specific skin shaders.

## Action Slot Contract

[action_curves.py](../nifblend/bridge/action_curves.py) owns native curve access.
Import creates one OBJECT slot, keyframe strip and channel bag; KF import binds
the slot to the rig. Reading an empty Action must not create slots or bags.

Export selects an explicit slot, the owner's active binding or unique slot-user
match, then a sole slot. Ambiguous slots fail rather than combine owners' curves.
Discovery may inspect all slots but export selects one per Action. Multiple
layers/strips or non-keyframe strips require baking first. Failed Actions are
reported/skipped; if none encode, cancel without replacing the destination.

Automatic timing uses only exported tracks in the selected slot, unless explicit
sequence metadata or manual Action range overrides it. Other slots cannot extend
the range. Preserve unsigned metadata through signed RNA storage. See
[Action tests](../nifblend/tests/test_action_curves.py) and native slot, pose and
save/reopen checks; legacy fakes cannot substitute for native acceptance.

## Export File Safety

[atomic_binary_writer](../nifblend/io/writer.py) stages beside the destination,
flushes/syncs/closes, then publishes. Path-based NIF/KF operators use it; direct
stream callers retain their existing behavior. Handled serialization/publication
failures remove staging files without changing previous output.

Batch no-overwrite is enforced at publication using an exclusive hard link,
including races after an initial existence check. Unsupported filesystems fail
safely. Reject duplicate normalized destinations, allow unrelated entries to
complete, and retain input-order results. Atomicity is per file, not per batch;
process termination can leave staging files, and network-filesystem atomicity or
power-loss durability is not certified. Test failures through registered operators.

## Starfield Resolution And Packed Imports

Follow the [Starfield format reference](format/UPSTREAM_STARFIELD.md) for codecs,
pins and evidence limits. Resolution uses an explicit Data root and mode, never
inferred game-wide roots. Mesh candidates are the normalized reference, `.mesh`
fallback when extensionless, then canonical `geometries/` without a doubled
prefix. Direct paths take precedence; do not add recursive basename substitution.
An import's `starfield_data_root` must not mutate preferences.

Archive access is read-only. Stage selected dependencies in a fresh empty root;
validate paths, duplicate records, chunk bounds, decoded sizes and complete mip
coverage before writing. Cap individual/aggregate output, never overwrite user
files, retain successful caches, and remove failed caches with separate cleanup
error reporting. Embedded mesh outer counts must match payload arrays; external
sidecar counts are authoritative when outer metadata disagrees.

BA2's `require_starfield_textures` is separate from ordinary NIF best-effort
materials; geometry-only import must not allocate materials/images or require
texture archives. Force lazy image decoding through pixels before validation:
`has_data` alone is insufficient. Reject missing image nodes, empty buffers and
unpacked generated placeholders. Pass `str(Path)` to Blender image loading.
Signed BC5 conversion produces a packed Non-Color float image; check signed
palettes, block/padding order, axis conversion and save/reopen. Verify native
scene-ID/cache rollback for exceptions and placeholder fallbacks. See
[packed tests](../nifblend/tests/test_starfield_packed_import.py).

## Starfield Reload And Materials

Stamp external slots, `starfield_lod_index` and JSON `starfield_bone_names` at
import. Never use unrelated FO4 primitive metadata as a slot index or current
group order as a palette. Reload weights by name, preserve custom groups only
on identical topology, and deliberately replace source geometry/weight edits.
Stage on an unlinked temporary object before swapping `obj.data`; copy group
locks/active index, material slots and compatible face assignments. Reject Edit
Mode/shape keys before decoding; preserve shared/fake-user old meshes on failure.
Check two reloads, named weights, group order, empty/object-linked slots, siblings
and injected failures against state captured immediately before each call.

`starfield_internal_lod_index` is independent of the external slot: zero selects
base triangles, positive indices select independent sidecar index buffers. Never
compact/reorder vertex streams or weights. Persist the choice on replacement
meshes and save/reopen; invalid/missing/empty buffers leave geometry unchanged.

The flat material adapter is experimental JSON. The separate MA40 single-layer
Objects/Components preview follows explicit IDs/channels, not Summary hints;
reject unknown components, multilayer graphs and UV overrides. Unresolved Parent
parameters stay a visible warning, not claimed CDB/inheritance support. Preserve
explicit numeric zero, reject nonfinite values, and keep roughness/metallic maps
Non-Color without changing shared images. Unknown fields belong to owned
`MaterialData.starfield_extras`, not an `id()` cache; Blender/export persistence
is not implemented.

Stage material graphs and path stamps before publication. Resolve effective
object-linked slots and preserve link modes; copy shared meshes before data-linked
replacement. Restore old slot/data and roll back new IDs on failure, retaining
fake-user materials. An optional build failure cleans partial allocations; failed
material/skin attachment reaches whole-import rollback. See
[mesh reload](../nifblend/tests/test_starfield_reload_mesh.py),
[LOD](../nifblend/tests/test_starfield_internal_lod.py) and
[material safety](../nifblend/tests/test_starfield_material_safety.py) tests.

## Starfield Skeletons

The single-file `starfield_skeleton_path` is explicit and optional, never guessed
from filenames or names alone. `starfield_skeleton_to_armature_data` validates
hierarchy, complete unique palette, bind counts and finite rigid unit-scale rest
transforms. Each palette bone's global rest times skin-to-bone bind must agree
with a common alignment within `5e-5` absolute matrix units. Remove that alignment
before bridge-unit conversion; do not assume it equals shape world or mutate
source tables.

Share the aligned rig across a shape's external LODs with identical source world
placement; attach modifiers only to skinned meshes. Rig creation, profile stamps
and weights belong inside whole-import rollback. Starfield's
`minimum_bone_length=1.0` avoids near-coincident float32 head/tail orientation
loss; preserve heads/bind metadata and other callers' defaults. Display length
is not a source bind translation.

Native acceptance compares posed vertices against source bind matrices and
independently checked skeleton transforms. Cover posed reloads, transformed LOD
sharing, failure cleanup and staged save/reopen, not just bone/group counts.
Folder/cell rigs, scaled rest hierarchies, physics and morphs remain outside this
path. See [skeleton tests](../nifblend/tests/test_starfield_skeleton.py).

## Starfield Folder And Cell Import

Capture only `starfield_data` and `resolution_mode` strings on the main thread
before shared decoding; workers must not access preferences/RNA. Default calls
without a root remain free of sidecar resolution. `BatchFileResult.starfield_meshes`
keys index the **final mesh list**, not blocks or LOD slots. Align metadata across
inline/external shapes and failed LODs. Reuse decoder, palette and skin helpers;
materialize smooth geometry, stamp references/LOD/palette/profile and apply weights
inside per-file rollback so a failed file leaves no earlier LOD behind. Disclose
omitted materials/skeletons rather than describing named groups as a rig.

Cells create one weighted object template per external LOD, consume it for the
first placement, then use `Object.copy()` to preserve group definitions. Instances
share meshes; independent rows use `Mesh.copy()`. Do not reapply skin per shared
row, which creates new groups. Every copy retains source profile/version/path,
mesh references, selected LOD and JSON palette for reload. The outer snapshot
owns templates, copies and links; a construction failure rolls back the whole
cell, while decode failures can retain valid files/slots with warnings.

Test sharing modes, recentering, nonzero CSV rotation/scale, named weights, mesh
users and absence of unused templates. Native checks need world vertices, two
reloads of one instance without changing siblings, and failures after some links
exist. See [folder](../nifblend/tests/test_starfield_batch.py) and
[cell](../nifblend/tests/test_starfield_cell.py) regressions. Group/placement parity
does not certify deforming skeletons, material fidelity or engine coordinates.
