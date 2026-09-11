# NifBlend Roadmap

The single public plan for remaining work. NifBlend is pre-alpha; these priorities
are not release dates or promises of complete game support. See the
[README](../README.md) for current workflows, [CHANGELOG.md](CHANGELOG.md) for
completed outcomes, and [CONTRIBUTING.md](CONTRIBUTING.md) for implementation gates.

## Completed Foundation

- [x] In-house schema generation from pinned XML, version-aware binary I/O,
  namespace-safe Blender extension packaging and automated regression gates.
- [x] Classic and packed static geometry import, supported materials and
  metadata, armature/skin import and bounded SSE geometry/skin export.
- [x] KF transform import/export, sequence and text-key metadata, menu/sidebar
  wiring and Blender slotted Actions. This includes the former Phase 10 milestone;
  its broader animation and game-acceptance follow-ups remain below.
- [x] Folder import/export, xEdit cell placements, LOD controls, preferences,
  texture utilities and scoped cleanup tools.
- [x] Import rollback, shared-image protection, atomic per-file exports, unsigned
  RNA preservation, corrected source transforms and bounded SSE layout/bind fixes.
- [x] Starfield external v1/v2 and embedded geometry, canonical path resolution,
  named weights, internal/external LODs, repeatable reload and folder/cell geometry.
- [x] Optional compatible single-file Starfield skeletons, bounded BA2 v2 staging,
  geometry-only import and a fixture-backed single-layer textured preview.

These are implemented slices, not complete format fidelity. Parser coverage of
particles, collision, controllers and opaque cloth is separate from scene behavior.
The last recorded full suite was **2,206 passed on 2026-09-10** with installed
Blender **5.1.1** smoke acceptance. Historical validation is scoped in the
[SSE](format/SSE_VERTEX_LAYOUT.md#verification) and
[Starfield](format/UPSTREAM_STARFIELD.md#verification) references; it does not
close the gates below.

## Correctness Priorities

### Export Fidelity

- [ ] Preserve corner-domain UV seams and split normals by building the required
  export vertex splits; cover colors, tangents and skin remapping across splits.
  The current mesh extractor reduces UVs to one per vertex and reads vertex normals.
- [ ] Split and assign geometry by effective material instead of using only the
  first slot. Verify shared materials, object-linked slots and per-face assignments.
- [ ] Define faithful rigid-object hierarchy/transform export. Local TRS and
  averaged nonuniform scale are insufficient for parented, sheared or scaled
  scenes. Do not treat the corrected skinned world/bind path as a general fix.
- [ ] Complete game-specific shape/shader, segment and dismember partition
  fidelity. Test edited imported bind metadata, scaled rest hierarchies and broader
  rigs. Independently validate culling bounds and in-game deformation.
- [ ] Add classic-game geometry export and assess Fallout-specific output as
  separate targets. Header presets and per-game partition helpers do not provide
  a complete export pipeline for those games.

Acceptance needs independent raw layout checks, installed single/batch operations,
rendered or posed comparisons and relevant game/tool validation. A NifBlend
writer-to-reader round-trip alone is not an external correctness oracle.

### Import And Animation

- [ ] Broaden strict type coverage from real failing records, with independently
  packed bytes, field boundaries and truncation checks. Do not skip unknown payloads
  silently or equate successful parsing with scene fidelity.
- [ ] Close folder/cell material, armature and remaining profile/geometry parity
  gaps. Verify source hierarchy, sharing, rollback and engine-side cell coordinates.
- [ ] Preserve an editable scene-node hierarchy and investigate billboard,
  visibility, material/controller and particle behavior independently of static import.
- [ ] Broaden KF acceptance using lawful external fixtures and matching rigs:
  interpolation, static transforms, uniform/nonuniform scale policy, timing,
  metadata and independent/game evaluation.
- [ ] Design NLA strip baking/selection, accumulation flags and in-place versus
  root-motion export. Controller-manager synthesis, non-text-key events and
  morph/particle animation are separate features, not implicit KF support.

### Starfield

- [ ] Extend material fidelity beyond experimental flat JSON and the bounded
  single-layer preview: inherited parameters, CDB, multilayer/skin shaders and
  independent image/render comparisons.
- [ ] Expand lawful fixture coverage for missing model dependencies, conflicting
  outer counts, archive versions/namespaces and resource resolution. Keep parse,
  staging, native import and complete-character counts distinct.
- [ ] Extend external-skeleton support to other/scaled rest hierarchies and
  folder/cell workflows only after bind, pose and ownership acceptance.
- [ ] Independently validate units, game-side placement and broader LOD behavior.
  Internal LOD selection is manual and does not implement distance switching.

The current supplied MA40 weapon files lack a referenced external geometry buffer;
the magazine preview does not establish full-weapon support. Likewise, named alien
weights and opaque cloth metadata do not establish complete rigs or cloth behavior.

## Deferred Features

Unscheduled, with no version assignment:

- General Starfield NIF/mesh/material export, including game-valid meshlets,
  culling and resource publication. A codec writer is not this pipeline.
- Morph/shape-key controllers, EGM/TRI companions and Starfield morph data, with
  preserved vertex correspondence across geometry edits.
- Collision primitives, Havok constraints and cloth/physics behavior. Keep
  MOPP generation separate until a licensed, independently validated backend exists.
- Direct plugin/ESM character assembly and broader archive indexing/extraction.
- Fallout 76 external mesh support beyond existing reference metadata; establish
  its actual format/version differences rather than assume Starfield equivalence.

## Future Integration Investigations

### Starfield Geometry Bridge

- [ ] Assess the **complete capability set** of
  [StarfieldMeshConverter / SGB](https://github.com/SesamePaste233/StarfieldMeshConverter),
  not only mesh export. Inventory documented features, registered operators and
  converter entry points, including mesh/material conversion, morphs, physics,
  LOD/meshlet handling and automation where source-backed.
- [ ] Map each capability to current coverage, missing work, source revision,
  dependencies and an independent acceptance check. Retain blocked/deferred rows.
- [ ] Assess Blender 5.x adaptation: the reviewed upstream targets Blender 3.5/3.6
  and states incompatibility with 4.0+. Compare native implementation, attributed
  ports and an optional isolated helper before selecting an approach.

Full-capability integration is the investigation goal, not a parity promise.
Existing import, export, morph and physics boundaries remain in effect.

### NifSkope

- [ ] Investigate both [niftools/nifskope](https://github.com/niftools/nifskope) and
  [fo76utils/nifskope](https://github.com/fo76utils/nifskope). Keep original and
  fork-specific findings distinct; do not transfer capabilities between them.
- [ ] Inventory reusable block/tree editing, validation/repair, mesh operations
  ("spells"), material/texture inspection, animation preview and format conversion.
- [ ] Explicitly assess the fo76utils fork's newer Starfield schema/game updates,
  material/CDB compatibility, internal/external geometry, meshlets/LODs and resource
  resolution. Evaluate glTF and headless commands as optional comparison tools.

The 2026-09-09 investigation baseline is fo76utils **2.0.dev11**, development
revision `b93328e6c8a71a7edb354781fbdab27c7d3a097c`, newer than the listed release
`v2.0.dev11-20251230`. Consult its pinned
[README](https://github.com/fo76utils/nifskope/blob/b93328e6c8a71a7edb354781fbdab27c7d3a097c/README.md)
and [changelog](https://github.com/fo76utils/nifskope/blob/b93328e6c8a71a7edb354781fbdab27c7d3a097c/CHANGELOG.md).
Do not assume the release binary contains every development feature. This work
does not commit to embedding NifSkope or making it a runtime requirement.

### Blender Niftools

The initial selective-incorporation review used
[blender_niftools_addon](https://github.com/niftools/blender_niftools_addon/tree/0305c8d50edd342d5e4b1cb5aad3da70ee5bc209)
revision `0305c8d50edd342d5e4b1cb5aad3da70ee5bc209` on 2026-09-09.

- [ ] Prioritize morph/EGM import, classic geometry export and body-part partition
  fidelity, followed by scene-controller semantics and a separate primitive
  collision investigation.
- [ ] Adapt selected behavior to NifBlend's generated schema, Blender 5.x Actions
  and staged I/O. Do not vendor the complete add-on or its runtime dependencies.
- [ ] Reproduce and address relevant upstream defects independently. The review's
  collision defect and morph/test limitations are acceptance gates, not functionality
  that NifBlend has acquired by reviewing the source.

### Integration Gates

All three investigations remain unscheduled. Before any implementation:

1. Record owning functions, pinned revisions, supported game/format versions and
   whether evidence is source inspection, an executed tool or native Blender.
2. Review licenses and notices per file/component, including generated schemas,
   Qt/native helpers, codecs and Havok/MOPP dependencies. A repository's root license
   is not blanket redistribution clearance.
3. Preserve morph/vertex correspondence, bind/transform semantics, shared Blender
   data and original assets. Run destructive tool operations only on isolated copies
   with explicit output paths; helpers must be optional unless separately approved.
4. Compare implementation/port/helper costs, packaging and failure behavior, then
   choose a bounded change with independent acceptance tests. Do not claim another
   tool's capabilities as NifBlend support.

## Release And Validation Gates

- [ ] Verify the declared Blender 5.0 minimum with isolated installed-extension
  background and GUI checks, including registration, RNA, images and Action slots.
- [ ] Validate relevant exports in independent tools and games. State the exact
  game/version and fixture scope; tool loading alone is not engine acceptance.
- [ ] Measure performance on a reproducible external corpus and compatible peer
  versions before making speedup claims. The benchmark harness is not a result.
- [ ] Run current CI gates and appropriate native checks for the release candidate,
  inspect the built ZIP, and keep lawfully obtained assets/derivatives external.
  No real fixture downloads or redistribution are implied by this roadmap.

## Architecture Decisions

- Keep the pinned XML and in-house generator as the schema source of truth;
  generated Python is not hand-maintained. Preserve strict drift and binary tests.
- Keep binary codecs independent of Blender, all RNA access on the main thread,
  package-relative runtime imports, explicit asset resolution and owned rollback.
- Retain supported NIF-only metadata in typed properties without claiming all
  source records survive scene edits or export.
- Target Blender 5.0+ and retain GPL-3.0-or-later. Consult
  [schema provenance](schema/UPSTREAM.md) and
  [reference history](vendor/UPSTREAM_NIFGEN.md) before incorporating upstream work.
- Maintain this roadmap, the changelog and existing technical guides instead of
  parallel public working plans or dated sample reports.