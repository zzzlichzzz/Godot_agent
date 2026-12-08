"""graphics.animation live corpus: native timeline -> installed HTTP -> Godot resources and rollback."""
import pytest

from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


@pytest.mark.needs_live
def test_animation_native_canvas_timeline_playback_and_resource_roundtrip(tmp_path):
    run_native_roundtrip(tmp_path, 'animation_roundtrip', 'ANIMATION_INSTALLED_ROUNDTRIP_OK',
                         scenario_directory='graphics', editor_plugin=True)
    output = (tmp_path / 'godot.log').read_text('utf-8')
    assert 'ERROR:' not in output, output
