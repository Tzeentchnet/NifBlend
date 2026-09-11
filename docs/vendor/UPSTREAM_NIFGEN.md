# nifgen: Reference-Only Placeholder

## Status

NifBlend does **not** vendor or depend on a runtime `nifgen` implementation.
[nifblend/vendor/nifgen/__init__.py](../../nifblend/vendor/nifgen/__init__.py)
is an empty compatibility placeholder, not a provider of historical submodules.
The in-house [tools/codegen/](../../tools/codegen/) pipeline emits the runtime
schema layer in [nifblend/format/generated/](../../nifblend/format/generated/)
from the pinned [schema snapshot](../schema/UPSTREAM.md).

## Contributor Policy

- Do not add runtime `nifgen` dependencies or hand-edit generated classes.
  Regenerate with `python -m tools.codegen`; use `--check` to detect drift.
- Add evidence-backed types through the dependency-closure
  [whitelist](../../tools/codegen/whitelist.py), not an upstream runtime tree.
- Keep runtime imports package-relative so Blender extension namespaces work.
  Follow the [contributor contracts](../CONTRIBUTING.md) for generation and tests.
- External implementations can inform format work, but a source reference is
  not permission to copy every file or bundle its dependencies.

## Reference Sources And History

The initial vendoring experiment combined the
[niftools/nifxml](https://github.com/niftools/nifxml) schema,
[Candoran2/new-pyffi](https://github.com/Candoran2/new-pyffi) primitive bindings
(`formats/nif/basic.py` and `versions.py`), and
[OpenNaja/cobra-tools](https://github.com/OpenNaja/cobra-tools) codegen and
`source/formats/base/` primitives. Local attempts encountered baked filesystem
paths, bare `nifgen.*` imports and invalid generated conditional syntax. These
are historical observations, not a current audit of those projects.

[blender_niftools_addon](https://github.com/niftools/blender_niftools_addon)
provides another reference for generated field order, version branches and
read/write semantics; cobra-tools is also a reference for the condition DSL.
NifBlend chose a locally reviewable schema-to-AST-to-emitter pipeline with
explicit type selection and drift checks instead of a pre-built runtime tree.
No formal clean-room process is claimed.

## License And Attribution

The frozen `nif.xml` snapshot and schema-derived output are documented as
GPL-3.0 in the [schema provenance](../schema/UPSTREAM.md); NifBlend declares
GPL-3.0-or-later in its [project metadata](../../pyproject.toml) and ships the
[GPL license text](../../LICENSE).

Before porting code, review the exact upstream revision, file/component license,
copyright notices, dependencies and redistribution requirements. Preserve
required notices and record attribution and modifications. Repository-level
labels do not provide blanket clearance for bundled components, binaries or
assets. Any approved port must respect the no-runtime-nifgen architecture.
This consolidation does not constitute a new source or license audit.
