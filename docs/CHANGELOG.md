# Changelog

Notable user-visible changes, following
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).
NifBlend remains pre-alpha.

## [Unreleased]

## [0.3.0] - 2026-09-10

### Added

- Blender 5.0+ extension packaging, import/export menus, NifBlend sidebar,
  per-game preferences, texture relinking/baking, cleanup and mesh-hygiene tools.
  Native acceptance has used Blender 5.1.1, not the declared 5.0 minimum.
- Version-aware NIF framing and generated records from pinned XML, with classic,
  packed, dynamic and skin-partition geometry import across supported Bethesda
  layouts. Added material previews, retained shader/mesh metadata, armature and
  skin import, and SSE-oriented selected-mesh and batch export.
- KF transform animation import/export with quaternion/Euler channels,
  sequence and text-key metadata, target-armature selection, Active Action and
  All Linked Actions export, and Skyrim SE/LE/Fallout 4 header presets.
- Folder import/export, xEdit script export and CSV cell placement with shared or
  copied meshes, optional recentering, LOD preview and game-specific metadata tools.
  A benchmark harness is available; comparative speed targets remain unverified.
- Starfield external v1/v2 mesh and embedded flag-512 geometry import, named
  weights, external/internal LOD selection, persistent reload metadata, and
  geometry support in folder and cell workflows. Single-file NIF import can
  attach an explicitly supplied compatible external skeleton. Loose and packed
  imports share exact-path, `.mesh` extension and canonical `geometries/` lookup.
- Selective **Import Starfield BA2** with persistent dependency staging, bounded
  BA2 v2 GNRL/DX10 raw/zlib support, single-layer material preview and signed BC5
  normal conversion. Geometry-only toggles skip materials/textures for BA2 and
  single-file Starfield NIF import while missing geometry remains an error. Strict
  packed-image checks remain distinct from ordinary NIF best-effort material loading.
- Generated scene, animation, particle, collision and connection-point records
  needed by tested files, plus Starfield `NiIntegersExtraData` and opaque
  `BSClothExtraData` parsing. Binary coverage does not add their simulation,
  scene animation or scene-export preservation.
- A dependency-free [installed-extension check](../scripts/check_extension.py)
  with isolated background/GUI Blender resources, registration cycles,
  save/reopen, slot/pose checks and failure injection.

### Changed

- Replaced the planned vendored `nifgen` runtime with in-house schema generation
  and a drift gate. Adopted GPL-3.0-or-later for the GPL-derived schema project;
  see [schema provenance](schema/UPSTREAM.md) and
  [reference history](vendor/UPSTREAM_NIFGEN.md).
- Consolidated public usage, limitations, contributor contracts and priorities
  into the existing guides. Dated reviews, sample histories and working plans
  are local-only under ignored `docs/dev/`; public docs do not depend on them.
- Removed the nonfunctional strict-mypy gate. Current CI checks Ruff lint and
  pytest, including codegen drift; formatting remains scoped to touched files
  while older baseline drift is retained. Native Blender and game acceptance
  remain separate checks described in [CONTRIBUTING.md](CONTRIBUTING.md).

### Fixed

- Installed extension imports, generated-type lookup and xEdit resource access
  now work under Blender's `bl_ext` namespace without a source checkout.
  Packaging retains the bundled xEdit script and stages the manifest beside the
  package entry point.
- Preserve unsigned mesh sentinels and shader/segment/LOD metadata through signed
  Blender RNA, save/reopen and re-registration. LE/SE shader controls disclose
  that the current flag conversion is a version restamp.
- Correct schema array arguments and widths, string/version handling, inherited
  type filters and early stops, unary-negation precedence, description escaping,
  unknown bitfield bits and row/column matrix serialization. Keep legacy framing,
  boolean widths, invalid-pose bytes and nonzero footer roots intact.
- Correct SSE descriptor offsets/stride, full-width positions, payload sizes,
  skinned partition buffers and influence pruning. Export authored rest matrices,
  bound world placement and inverse binds, restore imported roll, and compute
  conservative bone-local skin bounds. Invalid arrays, counts and unsupported
  binds reject safely. See [layout and evidence](format/SSE_VERTEX_LAYOUT.md).
- Wire materials, skin, armatures and source transforms through single-file import
  and bounded export. Correct dynamic/sub-index dispatch, classic shader routing,
  alpha-aware material caching and Morrowind collision-subtree exclusion. Report
  omitted effects instead of treating decoded records as implemented behavior.
- Preserve rooted source placement in folder import and compose it with CSV
  placement in cells. Avoid gimbal-lock orientation loss and full-turn angle
  precision loss without baking placement into shared local geometry.
- Roll back failed imports using allocation-owned snapshots, preserving existing
  unused/fake-user data, shared images and edited pixels. Isolate batch-file
  failures; roll back cell construction as a whole and remove unused templates.
  Reject unsupported modes and report cleanup failures.
- Stage NIF/KF/batch output before atomic per-file publication so handled failures
  do not truncate existing destinations. Reject duplicate batch destinations and
  enforce no-overwrite at publication, including races after preflight.
- Use Blender slotted Action channel bags, bind imported curves to the target
  rig, refresh bulk-inserted curves, and restrict export/timing to the selected
  owner's slot. Report ambiguous slots and unsupported layer/strip layouts.
- Correct Starfield position/weight/LOD/trailer layouts, unit conversion, wide
  bone indices and smooth normals. Share canonical `geometries/` resolution across
  loose and packed imports with exact-path precedence, and deduplicate configured
  asset roots case-insensitively on every host platform.
- Make Starfield mesh/material reloads repeatable and failure-safe, preserving
  source references, name-mapped weights, placement and shared-data siblings.
  Correct material zero values/PBR channels and replace object-ID extras caching
  with owned data. Do not hide material/skin attachment failures.

### Security

- Reject traversal, drive overrides and root escapes in texture, sidecar and cell
  asset resolution. Packed imports reject unsafe/ambiguous archive names,
  incomplete dependencies, invalid chunks/mips and oversized decoded output
  before publication; source archives are read-only.

### Verification And Limits

The last runtime verification before documentation consolidation, on
**2026-09-10**, passed **2,206 tests** and the installed Blender **5.1.1** smoke
check. Earlier native checks cover bounded geometry, poses, rollback and
save/reopen workflows. The tests were not rerun for this documentation-only edit.

Starfield evidence includes a textured MA40 magazine, a compatible external rig,
and five geometry-only packed alien imports. The alien inventory's **77 strict
parses** and **72 staging successes** are not 77 or 72 native import validations;
five missing buffers still fail. See [Starfield verification](format/UPSTREAM_STARFIELD.md#verification).

General game-ready export, UV/corner and multi-material fidelity, Blender 5.0,
broader KF evaluation and Starfield material/morph/physics/character assembly
remain open. Current user-facing bounds are in the
[README](../README.md#known-limitations); future work is in [ROADMAP.md](ROADMAP.md).

[Unreleased]: https://github.com/Tzeentchnet/NifBlend/compare/0.3.0...HEAD
[0.3.0]: https://github.com/Tzeentchnet/NifBlend/compare/0.2.0...0.3.0