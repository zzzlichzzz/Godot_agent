"""Real Compatibility preview/export material parity, not provider acceptance."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from python.formats.png import encode
from python.modules.modeling.editor.app import ModelingCore
from python.substrate.engine.modeling_scene import ModelingScene

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('boundary', [False, True], ids=['alpha-matrix', 'alpha-boundary'])
def test_native_preview_and_export_share_material_alpha_and_render(tmp_path, boundary):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file():
        pytest.skip('explicit real Godot required; skip is not native acceptance')
    core = ModelingCore()
    cases = [
        ('solid', 1, None), ('color_alpha', .4, None),
        ('opaque_png', 1, 'opaque.png'), ('png_alpha', 1, 'alpha.png'),
        ('png_color_alpha', .4, 'opaque.png'), ('both_alpha', .4, 'alpha.png'),
    ]
    if boundary:
        cases = [('solid', 1, None), ('near_one', .999999999, None),
                 ('near_one_opaque', .999999999, 'opaque.png'),
                 ('near_one_png', .999999999, 'alpha.png'),
                 ('below_one_png', .9999999, 'alpha.png'), ('zero', 0, 'alpha.png')]
    operations = [dict(op='material_add', material=dict(
        id='backdrop', name='Backdrop', color=[.05, .2, .8, 1], metallic=0, roughness=.8))]
    for index, (id_, alpha, texture) in enumerate(cases):
        operations.extend([
            dict(op='material_add', material=dict(id=id_, name=id_,
                 color=[.9, .45, .2, alpha], metallic=.1, roughness=.65)),
            dict(op='add', id=id_, type='box', material=id_,
                 geometry=dict(size=[1.1, 1.3, .15]), position=[(index-2.5)*1.5, 1, .2]),
            dict(op='add', id='back_'+id_, type='box', material='backdrop',
                 geometry=dict(size=[1.3, 1.5, .15]), position=[(index-2.5)*1.5, 1, -.2]),
        ])
        if texture:
            operations.append(dict(op='material_texture', id=id_, texture=dict(
                path='res://'+texture, source=None, filter='nearest', repeat=True)))
    document, _ = core.apply(core.new('parity'), operations, 'setup')
    original = core.serialize(document)
    scene = ModelingScene().serialize(core.export_spec(document))
    assert core.serialize(document) == original
    project = tmp_path/'project'
    project.mkdir()
    shutil.copytree(ROOT/'editor', project/'addons/godot_agent/editor',
                    ignore=shutil.ignore_patterns('*.uid', '__pycache__'))
    (project/'project.godot').write_text(
        'config_version=5\n[application]\nconfig/name="Material parity"\n'
        '[rendering]\nrenderer/rendering_method="gl_compatibility"\n', 'utf-8')
    (project/'model.tscn').write_bytes(scene)
    (project/'opaque.png').write_bytes(encode(2, 2, bytes([80, 240, 150, 255])*4))
    (project/'alpha.png').write_bytes(encode(2, 2, bytes([
        80, 240, 150, 0, 80, 240, 150, 255, 80, 240, 150, 255, 80, 240, 150, 64])))
    (project/'fixture.json').write_text(json.dumps(dict(
        meshes=core.meshes(document, [e['id'] for e in document['elements']])['meshes'],
        materials={m['id']: m for m in document['materials']},
        cases=[dict(id=id_, alpha=alpha, textured=texture is not None)
               for id_, alpha, texture in cases])), 'utf-8')
    shutil.copyfile(ROOT/'tests/godot/modeling/material_parity.gd', project/'probe.gd')
    env = dict(os.environ, APPDATA=str(tmp_path/'profile'),
               LOCALAPPDATA=str(tmp_path/'local-profile'))
    commands = [
        [godot, '--headless', '--editor', '--path', str(project), '--import'],
        [godot, '--path', str(project), '--rendering-method', 'gl_compatibility',
         '--resolution', '960x540', '--script', 'probe.gd', '--quit-after', '600'],
    ]
    for index, command in enumerate(commands):
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
                                errors='replace', env=env, timeout=120)
        output = result.stdout+'\n'+result.stderr
        (tmp_path/f'godot-{index}.log').write_text(output, 'utf-8')
        assert result.returncode == 0 and 'SCRIPT ERROR' not in output and 'Parse Error' not in output, output
    assert 'MODELING_MATERIAL_PARITY_OK' in output, output
    report = json.loads((project/'comparison.json').read_text('utf-8'))
    assert report['mismatches'] == []
    assert report['max_channel_difference'] <= 2
    for name in ('native.png', 'export.png'):
        assert (project/name).stat().st_size > 2000
    assert (project/'model.tscn').read_bytes() == scene
