"""Real local report/repair preview/Undo and fail-closed opt-in export, no provider."""
import json

import pytest

from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


@pytest.mark.needs_live
def test_local_safety_report_preview_one_undo_and_renderer_gate(tmp_path):
    run_native_roundtrip(tmp_path, 'safety_roundtrip', 'MODELING_SAFETY_NATIVE_OK',
                         editor_plugin=True)
    output = (tmp_path/'godot.log').read_text('utf-8')
    assert 'ERROR:' not in output, output
    evidence = json.loads((tmp_path/'project/safety-evidence.json').read_text('utf-8'))
    assert evidence['complete'] and evidence['repair_undo'] and evidence['rejected_no_effect']
    assert evidence['renderer_evidence'] == 'not_attested'
    assert evidence['gated_export_blocked'] and evidence['ordinary_export_available']
    assert evidence['images_transmitted'] is False
    assert not (tmp_path/'project/models').exists(), 'Only cancelled/blocked file preparation is allowed'


@pytest.mark.needs_live
@pytest.mark.parametrize('width', [1440, 960])
def test_safety_controls_layout_permission_snapshot_without_new_backend(tmp_path, monkeypatch, width):
    """Real widgets/ordinary publication; not qualification or new-backend acceptance."""
    monkeypatch.setenv('GODOT_AGENT_SAFETY_CONTROLS_WIDTH', str(width))
    run_native_roundtrip(tmp_path, 'safety_roundtrip', 'MODELING_SAFETY_NATIVE_OK',
                         editor_plugin=True)
    output = (tmp_path/'godot.log').read_text('utf-8')
    assert 'ERROR:' not in output, output
    evidence = json.loads((tmp_path/'project/safety-evidence.json').read_text('utf-8'))
    assert evidence['controls_width'] == width and evidence['complete']
    assert evidence['source_unchanged'] and evidence['permission_change_blocked']
    assert evidence['images_transmitted'] is False
    assert not (tmp_path/'project/models').exists()
