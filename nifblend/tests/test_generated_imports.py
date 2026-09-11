"""Smoke tests for the generated NIF schema layer.

Verifies that `python -m tools.codegen` output imports cleanly, that every
seed type listed in `tools.codegen.whitelist.SEED_TYPES` shows up in the
relevant `__all__`, and that `python -m tools.codegen --check` reports no
drift between the committed files and a fresh regeneration.

These tests guard against:

- Codegen changes (cond compiler, emit pipeline) that produce syntactically
  invalid Python — caught by the import.
- Forgetting to commit a regeneration after editing the emitter or the
  schema — caught by the `--check` drift test.
- Whitelist additions that silently drop out of the closure walker.
"""

from __future__ import annotations

import io
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from tools.codegen.whitelist import SEED_TYPES

_REPO_ROOT = Path(__file__).resolve().parents[2]


def test_generated_modules_import() -> None:
    from nifblend.format.generated import bitfields, blocks, enums, structs

    assert blocks.__all__, "blocks.__all__ should be non-empty"
    assert structs.__all__, "structs.__all__ should be non-empty"
    assert enums.__all__, "enums.__all__ should be non-empty"
    assert bitfields.__all__, "bitfields.__all__ should be non-empty"


def test_extension_namespace_imports() -> None:
    script = """
import importlib
import importlib.util
import runpy
import sys
import types
from pathlib import Path

root = Path(sys.argv[1])
runpy.run_path(str(root / "tests" / "conftest.py"))
sys.modules["nifblend"] = None
package_name = "bl_ext.test_repository.nifblend"
for namespace in ("bl_ext", "bl_ext.test_repository"):
    module = types.ModuleType(namespace)
    module.__path__ = []
    sys.modules[namespace] = module
package_root = root / "nifblend"
spec = importlib.util.spec_from_file_location(package_name, package_root / "__init__.py")
package = importlib.util.module_from_spec(spec)
sys.modules[package_name] = package
spec.loader.exec_module(package)
for path in sorted(package_root.rglob("*.py")):
    relative = path.relative_to(package_root)
    if "tests" in relative.parts:
        continue
    parts = relative.with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    importlib.import_module(".".join((package_name, *parts)))
preferences = importlib.import_module(package_name + ".preferences")
assert preferences.ADDON_PACKAGE == package_name
assert preferences.NIFBLEND_AddonPreferences.bl_idname == package_name
expected_prefs = object()
context = types.SimpleNamespace(preferences=types.SimpleNamespace(
    addons={package_name: types.SimpleNamespace(preferences=expected_prefs)}))
assert preferences.get_prefs(context) is expected_prefs
block_table = importlib.import_module(package_name + ".io.block_table")
blocks = importlib.import_module(package_name + ".format.generated.blocks")
assert block_table._resolve_block_class("NiNode") is blocks.NiNode
export_xedit = importlib.import_module(package_name + ".ops.export_xedit_pas")
expected_script = (package_root / "scripts" / "blender_export.pas").read_text(encoding="utf-8")
assert export_xedit.load_pas_text() == expected_script
assert sys.modules["nifblend"] is None
assert not any(name.startswith("nifblend.") for name in sys.modules)
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(_REPO_ROOT)],
        cwd=_REPO_ROOT.parent,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("bs_version", [83, 100, 130])
def test_fade_node_has_ninode_payload(bs_version):
    from nifblend.format.base import ReadContext
    from nifblend.format.generated.blocks import NiNode
    from nifblend.format.generated.structs import Matrix33, Vector3, string
    from nifblend.io.block_table import _resolve_block_class

    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    node = NiNode(
        name=string(index=0xFFFFFFFF),
        translation=Vector3(2, 3, 4),
        rotation=Matrix33(m11=1, m22=1, m33=1),
        scale=1,
        num_children=2,
        children=[3, 7],
    )
    stream = io.BytesIO()
    node.write(stream, context)
    payload = stream.getvalue()
    source = io.BytesIO(payload + b"trailer")
    decoded = _resolve_block_class("BSFadeNode").read(source, context)
    assert decoded.children == [3, 7]
    assert decoded.translation == Vector3(2, 3, 4)
    assert source.read() == b"trailer"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("bs_version", [83, 100, 130])
@pytest.mark.parametrize("controls_base_skeleton", [False, True])
@pytest.mark.parametrize("name_index, graph_index", [(0, 1), (0xFFFFFFFF, 0xFFFFFFFF)])
def test_behavior_graph_extra_data_raw_payload(
    bs_version, controls_base_skeleton, name_index, graph_index
):
    from nifblend.format.base import ReadContext
    from nifblend.io.block_table import _resolve_block_class

    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<IIB", name_index, graph_index, controls_base_skeleton)
    source = io.BytesIO(payload + b"trailer")

    decoded = _resolve_block_class("BSBehaviorGraphExtraData").read(source, context)

    assert decoded.name.index == name_index
    assert decoded.behaviour_graph_file == graph_index
    assert decoded.controls_base_skeleton is controls_base_skeleton
    assert source.read() == b"trailer"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("bs_version", [83, 100, 130])
def test_behavior_graph_extra_data_rejects_missing_boolean(bs_version):
    from nifblend.format.base import ReadContext
    from nifblend.io.block_table import _resolve_block_class

    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    source = io.BytesIO(struct.pack("<II", 0, 1))
    with pytest.raises(struct.error):
        _resolve_block_class("BSBehaviorGraphExtraData").read(source, context)


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize("extra_targets", [(), (3, -1, 7)])
def test_multi_target_transform_controller_raw_payload(bs_version, extra_targets):
    from nifblend.format.base import ReadContext
    from nifblend.io.block_table import _resolve_block_class

    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<iH4fiH", -1, 76, 1.5, -0.25, 2, 8, 2, len(extra_targets))
    payload += b"".join(struct.pack("<i", target) for target in extra_targets)
    source = io.BytesIO(payload + b"trailer")

    decoded = _resolve_block_class("NiMultiTargetTransformController").read(source, context)

    assert decoded.next_controller == -1
    assert decoded.flags & 0xFFFF == 76
    assert decoded.frequency == 1.5
    assert decoded.phase == -0.25
    assert decoded.start_time == 2
    assert decoded.stop_time == 8
    assert decoded.target == 2
    assert decoded.num_extra_targets == len(extra_targets)
    assert decoded.extra_targets == list(extra_targets)
    assert source.read() == b"trailer"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
def test_multi_target_transform_controller_rejects_short_target_list(bs_version):
    from nifblend.format.base import ReadContext
    from nifblend.io.block_table import _resolve_block_class

    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    source = io.BytesIO(struct.pack("<iH4fiHi", -1, 76, 1.5, -0.25, 2, 8, 2, 2, 3))
    with pytest.raises(struct.error):
        _resolve_block_class("NiMultiTargetTransformController").read(source, context)


def test_seed_types_present_in_closure() -> None:
    """Every seed type should land in either blocks or structs after closure
    expansion. Catches whitelist entries the parser silently drops."""
    from nifblend.format.generated import blocks, structs
    from tools.codegen.emit import _class_name

    emitted = set(blocks.__all__) | set(structs.__all__)
    missing = [name for name in SEED_TYPES if _class_name(name) not in emitted]
    assert not missing, f"seed types missing from generated output: {missing}"


def test_codegen_check_no_drift() -> None:
    """Re-running codegen must produce byte-identical output to what's
    committed. Forces contributors to regenerate after editing the emitter."""
    result = subprocess.run(
        [sys.executable, "-m", "tools.codegen", "--check"],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.fail(
            "codegen --check reported drift; run `python -m tools.codegen` "
            f"and commit the result.\nstderr:\n{result.stderr}"
        )
