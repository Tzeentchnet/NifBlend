# NifBlend

NIF and KF tools for Bethesda modding in Blender 5.0+.

**Pre-alpha:** import coverage is broader than export coverage. Native acceptance
has been run in Blender **5.1.1**; Blender 5.0 is the declared minimum, not a
verified compatibility result. An import or self-round-trip does not establish
game-ready output. See [Known Limitations](#known-limitations).

## Installation

Install a NifBlend extension ZIP through Blender's **Preferences > Get Extensions >
Install from Disk**, then enable it. A GitHub source archive is not an installable
extension ZIP. To build one from a checkout:

```powershell
python -m pip install -e ".[dev]"
python scripts/build_extension.py --blender "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
```

The builder writes `dist/nifblend-<version>-blender.zip`. It packages the extension,
manifest, license, README and bundled xEdit script, not the docs or test assets.
Blender provides the runtime environment; no vendored `nifgen` is required.

## Current Coverage

Support is specific to file layouts and workflows, not a promise that every file
from a listed game will work.

| Area | Implemented Scope |
| --- | --- |
| Morrowind, Oblivion, Fallout 3 / New Vegas, Skyrim LE | Classic triangle and strip geometry, classic or game-specific shader properties, and supported armature/skin records. |
| Skyrim SE | Static, dynamic and partition-backed packed geometry; materials, armatures and skin import; SSE-oriented NIF export. |
| Fallout 4 / Fallout 76 | Supported packed shapes, shader records and metadata, including FO4 segments and FO76 mesh-reference controls. This is not general per-game export. |
| Starfield | External v1/v2 meshes and embedded BSGeometry geometry, UVs, smooth normals, named weights, LODs, optional compatible external skeleton and bounded material preview. Import only. |
| KF animation | Transform animation import/export, quaternion or Euler channels, sequence/text-key metadata and Blender slotted Actions. Export presets cover Skyrim SE, Skyrim LE and Fallout 4 headers, not engine acceptance. |
| Folder and cell workflows | Batch geometry import/export and xEdit CSV placements. Starfield folder/cell imports retain named weights and reload metadata, but do not import materials or external rigs. |

Materials use Principled BSDF previews and retained NIF metadata where supported.
They do not reproduce every engine shader. The NifBlend sidebar also provides
LOD controls, texture relinking, cleanup and game-specific metadata tools.

## Basic Workflows

- **NIF:** use **File > Import > NIF** in Object Mode. Configure the matching
  game's `Data` root in NifBlend preferences to resolve textures and sidecars.
  Use **File > Export > NIF** for selected meshes, subject to the export limits below.
- **KF:** import onto a selected or explicitly chosen armature. For export, choose
  the target rig, **Active Action** or **All Linked Actions**, FPS and a version
  preset. Auto uses the rig's stamped game profile. Read warnings for skipped
  actions or missing bones; matching names alone do not ensure compatible rigs.
- **Folder:** use the NIF Folder import/export entries. Batch import reports
  failures per file and retains successful imports when cleanup succeeds.
- **Cell:** export the bundled xEdit Cell Script, run it in xEdit to produce a
  placement CSV, then import the NIF Cell with its mesh root. Duplicate placements
  can share mesh data; recentering is optional. This is not direct plugin/ESM import.

## Starfield Import

Recent compatibility improvements cover both loose and packed mods. External
mesh references now share exact-path, `.mesh` extension and canonical
`geometries/` lookup. Tested `NiIntegersExtraData` and opaque
`BSClothExtraData` records no longer block strict parsing, and geometry-only
mode can bypass unsupported material and texture dependencies without treating
missing geometry as optional. This is parsing and import support only; cloth
simulation and round-trip preservation of those records are not implemented.

### Loose Assets

Set the Starfield `Data` root to a directory containing the referenced assets,
then import the NIF. Keep original directory structure, including `geometries/`,
`materials/` and `textures/` where present. The resolver tries explicit mesh paths
first, adds `.mesh` for extensionless references, then tries the canonical
`geometries/` namespace. It does not guess recursively by basename.

Disable **Starfield Materials** in the NIF dialog for geometry-only import.
An optional **Starfield Skeleton** path can attach a compatible external rest
hierarchy during single-file import. Incompatible binds cancel the import;
named vertex groups alone are not a complete deforming rig.

### Packed Assets

Use **Import Starfield BA2** to select a main archive, enter its game-relative
member in **NIF Path**, and provide **Texture Archive** when needed for preview. The
operator stages the selected NIF and required dependencies into a persistent
cache, then imports them without changing the configured Data root.

Disable **Import Materials** to skip material and texture staging, including the
texture archive. Missing geometry remains an error. Supported archives are
bounded BA2 v2 GNRL/DX10 with raw or zlib data; v3, LZ4 and cubemaps are rejected.
This is selective dependency staging, not a general archive extractor.

Keep a successful import's cache while using external images or reloading the
mesh/material. Saving a `.blend` does not by itself preserve every external
dependency. Failed operations attempt scene and newly staged-cache cleanup;
existing source files are not overwritten.

The success report gives the model cache path under Blender's user data-files
`nifblend/ba2-cache/` directory. Reload uses the configured Starfield Data root,
not an automatic archive lookup: point that root at the reported model directory
when reloading its staged dependencies. Cache removal is manual after those
dependencies are no longer needed; packed images alone do not preserve mesh reloads.

### Reload And Materials

The Starfield sidebar can reload stamped external meshes and materials after a
source or root change. Mesh reload retains placement and supported state, isolates
shared-mesh siblings, and rejects unsafe topology, palette, mode or shape-key
changes. Internal sidecar LOD selection changes triangle buffers; populated NIF
LOD slots remain separate imported objects. Embedded geometry has no external
mesh path to reload.

Material preview supports experimental JSON manifests and a bounded real-game
single-layer object graph. A textured MA40 magazine has passed native render and
packed-image save/reopen checks. That does not establish general `.mat` support:
inherited parameters, CDB, multilayer and skin shaders remain unsupported.
Packed imports with materials enabled reject missing images and placeholders;
ordinary loose NIF material loading remains best effort with warnings.

The [Starfield format reference](docs/format/UPSTREAM_STARFIELD.md) documents
layout, source attribution and bounded [verification](docs/format/UPSTREAM_STARFIELD.md#verification).
Use only assets you have permission to access. Game/mod files and derivatives
are not included in this repository or extension.

## Known Limitations

- NIF export is SSE-oriented, not a universal writer for every detected game.
  It requires triangulated geometry and enforces SSE count/layout limits.
  General Starfield export is not implemented.
- Export currently chooses the first material slot and one UV per vertex;
  corner UV seams and split normals are not fully represented. Rigid-object
  export uses local transforms and averages nonuniform scale, so parented,
  sheared or nonuniformly scaled scenes need careful validation. The corrected
  skinned bind/world path does not resolve these general rigid-export limits.
- Retained flags and bind metadata do not make scene export lossless. Unknown
  block types can prevent parsing. Recognized physics, particle, controller and
  opaque cloth records do not imply imported simulation or playback.
- KF does not provide general NLA baking, root-motion extraction or arbitrary
  layered Action evaluation. Ambiguous slots and unsupported layer/strip layouts
  are reported. Real-game animation acceptance remains pending.
- Starfield morphs, cloth simulation, physics, general material fidelity and
  ESM character assembly are deferred. Present sidecars can disagree with NIF
  declared counts; successful parsing or staging is not proof of a complete model.
- Blender 5.0 compatibility, broad game-engine validation and comparative
  performance targets remain unverified. Keep originals and inspect exports
  independently before using them in a mod.

## Development And References

- [docs/CHANGELOG.md](docs/CHANGELOG.md): release history and unreleased changes.
- [docs/ROADMAP.md](docs/ROADMAP.md): current priorities and deferred work.
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md): setup, checks and safety contracts.
- [docs/format/SSE_VERTEX_LAYOUT.md](docs/format/SSE_VERTEX_LAYOUT.md): SSE layout and export evidence.
- [docs/format/UPSTREAM_STARFIELD.md](docs/format/UPSTREAM_STARFIELD.md): Starfield formats and evidence.
- [docs/schema/UPSTREAM.md](docs/schema/UPSTREAM.md): pinned XML and regeneration procedure.
- [docs/vendor/UPSTREAM_NIFGEN.md](docs/vendor/UPSTREAM_NIFGEN.md): parser architecture and reference history.

## License

GPL-3.0-or-later. The generated schema layer derives from
[niftools/nifxml](https://github.com/niftools/nifxml), whose XML is GPL-3.0.
See [LICENSE](LICENSE) and the public provenance references above.