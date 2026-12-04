"""Native drawing, shader pixels, confirmed bundle and cross-mode exchange on installed EXE."""
import pytest
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


@pytest.mark.needs_live
def test_graphics_pixels_publication_sprite_and_model_through_installed_server(tmp_path):
    run_native_roundtrip(tmp_path, 'roundtrip', 'GRAPHICS_INSTALLED_ROUNDTRIP_OK', scenario_directory='graphics', editor_plugin=True)
    remaining = sorted(p.relative_to(tmp_path/'project/art').as_posix()
                       for p in (tmp_path/'project/art').rglob('*') if p.is_file())
    assert remaining == ['native/native.png.import'], 'rollback must preserve only the engine-owned sidecar'
