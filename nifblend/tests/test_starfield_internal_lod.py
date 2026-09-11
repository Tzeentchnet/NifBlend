"""Internal triangle LODs share vertex attributes but have independent indices."""

from io import BytesIO

import numpy as np
import pytest

from nifblend.bridge.external_assets import StaticExternalAssetResolver
from nifblend.bridge.games.starfield import StarfieldExternalMeshError, decode_external_mesh
from nifblend.bridge.mesh_in import BSGeometryMeshRef
from nifblend.format.starfield_mesh import StarfieldMeshData, StarfieldMeshLOD, write_starfield_mesh
from nifblend.ops import games_starfield

from .test_starfield_reload_mesh import reload_state as reload_state


@pytest.fixture(params=[1, 2])
def sidecar(tmp_path, request):
    source = StarfieldMeshData(
        magic=request.param,
        positions=np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=np.float32),
        triangles=np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32),
        uv=np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=np.float32),
        normals=np.tile([0, 0, 1], (4, 1)).astype(np.float32),
        num_weights_per_vertex=1,
        bone_indices=np.array([[0], [1], [0], [1]], dtype=np.uint16),
        bone_weights=np.ones((4, 1), dtype=np.float32),
        lods=[
            StarfieldMeshLOD(0, 3, triangles=np.array([[1, 3, 0]], dtype=np.uint32)),
            StarfieldMeshLOD(0, 3, triangles=np.array([[3, 2, 1]], dtype=np.uint32)),
        ],
    )
    stream = BytesIO()
    write_starfield_mesh(stream, source)
    path = tmp_path / "internal.mesh"
    path.write_bytes(stream.getvalue())
    resolver = StaticExternalAssetResolver(meshes={"internal": path})
    ref = BSGeometryMeshRef(lod_index=2, has_mesh=True, mesh_path="internal")
    return ref, resolver, source


@pytest.mark.parametrize("internal_lod", [0, 1, 2])
def test_decode_selects_internal_buffer_without_changing_vertices(sidecar, internal_lod):
    ref, resolver, source = sidecar
    base = decode_external_mesh(ref, resolver=resolver)
    selected = decode_external_mesh(ref, resolver=resolver, internal_lod_index=internal_lod)
    expected = source.triangles if internal_lod == 0 else source.lods[internal_lod - 1].triangles
    np.testing.assert_array_equal(selected.mesh.triangles, expected)
    assert selected.lod_index == 2
    for field in ("positions", "uv", "normals", "bone_indices", "bone_weights"):
        np.testing.assert_array_equal(getattr(selected.mesh, field), getattr(base.mesh, field))


@pytest.mark.parametrize("invalid", [-1, 3, 1.5, "1"])
def test_decode_rejects_invalid_internal_lod(sidecar, invalid):
    ref, resolver, _ = sidecar
    with pytest.raises(StarfieldExternalMeshError, match="internal LOD"):
        decode_external_mesh(ref, resolver=resolver, internal_lod_index=invalid)


@pytest.mark.parametrize("missing", [False, True])
def test_decode_rejects_empty_or_missing_internal_buffer(sidecar, missing):
    ref, resolver, source = sidecar
    source.lods = (
        [] if missing else [StarfieldMeshLOD(0, 0, triangles=np.empty((0, 3), dtype=np.uint32))]
    )
    with resolver.resolve_mesh(ref.mesh_path).open("wb") as stream:
        write_starfield_mesh(stream, source)
    with pytest.raises(StarfieldExternalMeshError, match="internal LOD"):
        decode_external_mesh(ref, resolver=resolver, internal_lod_index=1)


def test_reload_retains_internal_selection(reload_state, monkeypatch):
    state = reload_state
    seen = []

    def decode(ref, **kwargs):
        seen.append((ref.lod_index, kwargs["internal_lod_index"]))
        return state.decoded

    monkeypatch.setattr(games_starfield, "decode_external_mesh", decode)
    state.obj.data.nifblend_shape.starfield_internal_lod_index = 1
    for _ in range(2):
        assert state.operator.execute(state.context) == {"FINISHED"}
        assert state.obj.data.nifblend_shape.starfield_internal_lod_index == 1
    assert seen == [(2, 1), (2, 1)]


def test_unavailable_internal_lod_retains_current_mesh(reload_state, monkeypatch):
    state = reload_state
    original = state.obj.data

    def decode(*args, **kwargs):
        raise StarfieldExternalMeshError("Unavailable internal LOD 9")

    monkeypatch.setattr(games_starfield, "decode_external_mesh", decode)
    original.nifblend_shape.starfield_internal_lod_index = 9
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.obj.data is original and not state.created and not state.removed
