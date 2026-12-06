"""View-only native UV/face diagnostics, plus the delivered chest on a disposable copy."""
import hashlib
import json
import os
from pathlib import Path
import shutil

import pytest

from python.formats.png import encode
from python.modules.modeling.editor.app import ModelingCore
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.needs_live
@pytest.mark.parametrize('case', ['non_square', 'chest'])
def test_native_uv_modes_faces_hinge_and_unchanged_source(tmp_path, case):
    core = ModelingCore()
    project = tmp_path/'project'
    project.mkdir()
    preserved = {}
    if case == 'chest':
        directory = os.environ.get('GODOT_AGENT_CHEST_EXAMPLE_DIR')
        assert directory, 'Explicit delivered chest directory required; missing assets are not success.'
        directory = Path(directory)
        source = directory/'chest.gamodel.json'
        preserved = {p: digest(p) for p in directory.rglob('*') if p.is_file()}
        document = core.parse(source.read_bytes())
        destination = project/'addons/godot_agent/examples/modeling/chest'
        destination.mkdir(parents=True)
        prefix = 'res://addons/godot_agent/examples/modeling/chest/'
        for material in document['materials']:
            texture = material.get('texture')
            if not texture:
                continue
            assert texture['path'].startswith(prefix)
            relative = Path(texture['path'].removeprefix(prefix))
            target = destination/relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(directory/relative, target)
        # Explicit temporary migration, not loading/mutating the user's source.
        wood = next(m for m in document['materials'] if m['id'] == 'wood')['texture']
        document, _ = core.apply(document, [dict(op='material_texture', id='wood', texture=wood)], 'fixture-tile')
        focus, moving = 'body', 'lid'
    else:
        rgba = bytes(v for y in range(32) for x in range(16)
                     for v in ((180, 65, 25, 255) if y % 8 < 2 else (80+x*6, 140, 85, 255)))
        (project/'tile.png').write_bytes(encode(16, 32, rgba))
        document, _ = core.apply(core.new('uv_native'), [
            dict(op='add', id='body', type='group', basis=[2,0,0,0,3,0,0,0,4]),
            dict(op='add', id='box', type='box', parent='body', geometry=dict(size=[2,1,.5])),
            dict(op='material_texture', id='default', texture=dict(path='res://tile.png', source=None,
                                                                filter='nearest', repeat=True)),
        ], 'fixture')
        focus, moving = 'box', None
    source = project/'fixture.gamodel.json'
    source.write_bytes(core.serialize(document))
    before = digest(source)
    ids = [e['id'] for e in document['elements'] if e['type'] != 'group']
    expected = core.meshes(document, ids)['meshes']
    (project/'uv-fixture.json').write_text(json.dumps(dict(focus=focus, moving=moving,
        count=len(ids), expected=expected, case=case)), encoding='utf-8')
    run_native_roundtrip(tmp_path, 'uv_diagnostics', 'MODELING_UV_DIAGNOSTICS_NATIVE_OK', editor_plugin=True)
    output = (tmp_path/'godot.log').read_text('utf-8')
    assert 'ERROR:' not in output, output
    result = json.loads((project/'uv-native-evidence.json').read_text('utf-8'))
    assert result['captures'] >= (50 if case == 'chest' else 5)
    assert result['meshes'] == len(ids) and not result['source_mutated'] and not result['images_transmitted']
    assert digest(source) == before
    assert all(digest(p) == h for p, h in preserved.items())
