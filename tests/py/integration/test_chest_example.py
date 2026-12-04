"""Check local MCP chest assets independently of presentation rendering."""
import hashlib
import json
import os
from pathlib import Path

import pytest

from python.formats.png import decode
from python.modules.graphics.editor.domain.raster import composite
from python.modules.modeling.editor.domain.document import triangle_count, validate

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = Path(os.environ.get('GODOT_AGENT_CHEST_EXAMPLE_DIR') or ROOT/'examples/modeling/chest')
BASE = 'res://addons/godot_agent/examples/modeling/chest/'
pytestmark = pytest.mark.needs_live


@pytest.fixture(scope='module', autouse=True)
def require_local_chest_assets():
    if not EXAMPLE.is_dir():
        pytest.fail('Local chest assets are not distributed with source. Set '
            'GODOT_AGENT_CHEST_EXAMPLE_DIR to the chest directory; missing assets '
            'are not acceptance.', pytrace=False)


def test_chest_source_retains_hollow_body_and_independent_lid():
    source = json.loads((EXAMPLE/'chest.gamodel.json').read_text('utf-8'))
    model = validate(source)
    rows = {row['id']: row for row in model['elements']}
    assert len(rows) == 79 and sum(row['type'] != 'group' for row in rows.values()) == 77
    assert sum(triangle_count(row) for row in rows.values()) == 1256
    assert rows['body']['parent'] is None and rows['lid']['parent'] is None
    assert rows['lid']['position'] == [0, .745, .445] and rows['lid']['pivot'] == [0, 0, 0]
    for name in ('floor', 'front', 'back', 'left', 'right', 'lock', 'hinge_0', 'hinge_1'):
        assert rows[name]['parent'] == 'body'
    for name in ('hasp', 'lid_front_lip', 'roof_0', 'roof_8', 'cheek_left_3'):
        assert rows[name]['parent'] == 'lid'
    assert rows['front']['geometry']['size'][2] < .1
    assert rows['left']['geometry']['size'][0] < .1
    for material in model['materials']:
        if material['id'] in ('wood', 'iron'):
            texture = material['texture']
            assert texture['path'] == BASE+'textures/'+material['id']+'.png'
            assert texture['filter'] == 'nearest' and texture['repeat'] is True


@pytest.mark.parametrize('name', ['wood', 'iron'])
def test_chest_texture_retains_exact_editable_pixels(name):
    raw = (EXAMPLE/'textures'/(name+'.png')).read_bytes()
    width, height, pixels = decode(raw)
    doc = json.loads((EXAMPLE/'textures'/(name+'.gagraphics.json')).read_text('utf-8'))
    assert (width, height) == (32, 32) and len(doc['layers']) == 6
    assert composite(doc) == pixels and set(pixels[3::4]) == {255}
    receipt = json.loads((EXAMPLE/'acceptance.json').read_text('utf-8'))
    assert hashlib.sha256(raw).hexdigest() == receipt['textures'][name]['png_sha256']
    preset = (EXAMPLE/'textures'/(name+'.png.import')).read_text('utf-8')
    assert 'compress/mode=0' in preset and 'mipmaps/generate=false' in preset
    assert 'detect_3d/compress_to=0' in preset


def test_chest_receipt_matches_delivered_files_and_integration_boundary():
    receipt = json.loads((EXAMPLE/'acceptance.json').read_text('utf-8'))
    for name, expected in receipt['files'].items():
        assert hashlib.sha256((EXAMPLE/name).read_bytes()).hexdigest() == expected, name
    assert receipt['transcript']['calls']['modeling_ai'] == 5
    assert receipt['transcript']['calls']['graphics_ai'] == 28
    assert receipt['transcript']['image_previews'] == 10
    assert receipt['transcript']['mcp_error_responses'] == 0
    assert 'NOT' in receipt['provenance']['animation_and_presentation']
    assert receipt['model']['one_step_geometry_undo_redo'] is True
    raw = (EXAMPLE/'chest.gamodel.json').read_bytes()
    scene = (EXAMPLE/'chest.tscn').read_text('utf-8')
    assert hashlib.sha256(raw).hexdigest() in scene
    assert 'res://models/chest/' not in scene and 'res://art/chest/' not in scene
