"""The delivered 32x32 examples retain editable sources and exact transparent exports."""
import hashlib
import json
from pathlib import Path

import pytest

from python.formats.png import decode
from python.modules.graphics.editor.domain.raster import composite

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = ROOT/'examples/graphics/sonic32'


@pytest.mark.parametrize('name,opaque', [('reference', 450), ('side', 400)])
def test_editable_sonic_example_matches_png_and_nearest_scene(name, opaque):
    raw = (EXAMPLES/(name+'.png')).read_bytes()
    width, height, pixels = decode(raw)
    document = json.loads((EXAMPLES/(name+'.gagraphics.json')).read_text('utf-8'))
    assert (width, height) == (document['width'], document['height']) == (32, 32)
    assert len(document['layers']) == 6 and composite(document) == pixels
    assert set(pixels[3::4]) == {0, 255}
    assert pixels[3::4].count(255) == opaque
    assert len({pixels[i:i+4] for i in range(0, len(pixels), 4) if pixels[i+3]}) == 18
    assert all(not pixels[(y*32+x)*4+3] for y in range(32) for x in (0, 31))
    assert not any(pixels[:128]) and not any(pixels[-128:])
    assert all(pixels[i:i+4] == bytes(4) for i in range(0, len(pixels), 4) if not pixels[i+3])
    scene = (EXAMPLES/(name+'.tscn')).read_text('utf-8')
    assert f'path="res://addons/godot_agent/examples/graphics/sonic32/{name}.png"' in scene
    assert 'texture_filter = 1' in scene
    receipt = json.loads((EXAMPLES/'acceptance.json').read_text('utf-8'))
    assert receipt['artworks'][name]['png_sha256'] == hashlib.sha256(raw).hexdigest()
    assert receipt['artworks'][name]['one_step_undo'] is True


def test_sonic_examples_are_distinct_and_preview_is_not_an_export():
    assert (EXAMPLES/'reference.png').read_bytes() != (EXAMPLES/'side.png').read_bytes()
    assert (EXAMPLES/'comparison.png').read_bytes()[:8] == b'\x89PNG\r\n\x1a\n'
    assert 'not_animation' in json.loads((EXAMPLES/'acceptance.json').read_text('utf-8'))['limitations']
