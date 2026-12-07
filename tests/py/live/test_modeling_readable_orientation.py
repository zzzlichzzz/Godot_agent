"""Outside-readable geometry/PNG markers, including deliberately mirrored controls."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from python.formats.png import encode
from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.skill.service import build_skill
from python.substrate.engine.modeling_scene import ModelingScene

ROOT = Path(__file__).resolve().parents[3]


def orientation_examples():
    text = build_skill(None).load(['orientation'])['text']
    def data(prefix):
        return json.loads(next(line[len(prefix):] for line in text.splitlines()
                               if line.startswith(prefix)))
    return data('Readable frames JSON: '), data('Asymmetric marker JSON: ')


def point(right, up, s, t):
    return [right[k]*s+up[k]*t for k in range(3)]


def geometry(frame, outline, mirrored=False, textured=False, mirrored_uv=False):
    points = [(.7-s,t) if mirrored else (s,t) for s,t in outline]
    # A reflected outline needs reversed loops, with UVs still attached to corners.
    if mirrored:
        points.reverse()
    corners = [dict(id=f'c{i}',vertex=f'v{i}',
        uv=[1-s/.7 if mirrored_uv else s/.7,1-t]) for i,(s,t) in enumerate(points)]
    return dict(vertices=[dict(id=f'v{i}',position=point(frame['right'],frame['up'],s,t))
                          for i,(s,t) in enumerate(points)],
        faces=[dict(id='front',material='ink' if textured else 'default',
                    uv_island='label',corners=corners)],
        uv_islands=[dict(id='label',faces=['front'])])


@pytest.mark.needs_live
def test_outside_readable_geometry_and_png_are_preserved_not_automatically_mirrored(tmp_path, monkeypatch):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file():
        pytest.skip('requires selected real Godot and a renderer; skip is not acceptance')
    # Keep native serializer/import/runtime profiles away from the user's game.
    for key, name in [('TEMP','scratch'),('TMP','scratch'),('APPDATA','roaming'),('LOCALAPPDATA','local')]:
        (tmp_path/name).mkdir(exist_ok=True)
        monkeypatch.setenv(key,str(tmp_path/name))
    frames, marker = orientation_examples()
    core = ModelingCore()
    operations = [dict(op='upgrade_schema',version=5),
        dict(op='material_set',id='default',changes=dict(color=[1,1,1,1])),
        dict(op='material_add',material=dict(id='ink',name='PNG',color=[1,1,1,1],metallic=0,roughness=1)),
        dict(op='material_texture',id='ink',texture=dict(path='res://marker.png',source=None,filter='nearest',repeat=True))]
    cases = []
    definitions = [(name,frame,[1,0,0,0,1,0,0,0,1]) for name,frame in frames.items()]
    definitions += [('tilted',frames['front'],[1,0,0,0,.8,.6,0,-.6,.8]),
                    ('rotated_parent',frames['front'],[0,0,-1,0,1,0,1,0,0])]
    for number,(name,frame,basis) in enumerate(definitions):
        operations.append(dict(op='add',id=name,type='group',position=[number*4,0,0],basis=basis))
        for mode in ('geometry','geometry_mirrored','png','png_mirrored'):
            textured = mode.startswith('png')
            outline = [[0,0],[0,1],[.7,1],[.7,0]] if textured else marker['outline']
            operations.append(dict(op='add',type='mesh',id=f'{name}_{mode}',parent=name,
                geometry=geometry(frame,outline,mirrored=mode=='geometry_mirrored',
                                  textured=textured,mirrored_uv=mode=='png_mirrored')))
        cases.append(dict(id=name,frame=frame))
    document, _ = core.apply(core.new('readable_markers'),operations,'readable-fixture')
    before = core.serialize(document)
    spec = core.export_spec(document)
    # The exporter must preserve the authored pairs, including intentional mirroring.
    by_id = {row['id']:row for row in document['elements']}
    for row in spec['elements']:
        if row['type'] != 'editable_mesh':
            continue
        authored = by_id[row['id']]['geometry']
        positions = {v['id']:v['position'] for v in authored['vertices']}
        pairs = {(tuple(positions[c['vertex']]),tuple(c['uv']))
                 for face in authored['faces'] for c in face['corners']}
        assert all((tuple(p),tuple(uv)) in pairs for surface in row['mesh']['surfaces']
                   for p,uv in zip(surface['vertices'],surface['uvs']))
    scene = ModelingScene().serialize(spec)
    assert core.serialize(document) == before and b'script =' not in scene
    project = tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n','utf-8')
    (project/'model.tscn').write_bytes(scene)
    pixels = bytes(channel for y in range(10) for x in range(7)
        for channel in ((255,255,255,255) if x<2 or y<2 or (4<=y<6 and x<6) else (0,0,0,255)))
    (project/'marker.png').write_bytes(encode(7,10,pixels))
    (project/'fixture.json').write_text(json.dumps(dict(cases=cases,spec=spec)),'utf-8')
    shutil.copyfile(ROOT/'tests/godot/modeling/readable_orientation.gd',project/'verify.gd')
    for name, args in [('import',['--headless','--editor','--import']),
                       ('render',['--rendering-method','gl_compatibility','--script','verify.gd','--quit-after','1800'])]:
        result = subprocess.run([godot,'--path',str(project),*args],cwd=project,
            capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90)
        output = result.stdout+'\n'+result.stderr
        (tmp_path/f'orientation-{name}.log').write_text(output,'utf-8')
        assert result.returncode==0 and 'SCRIPT ERROR' not in output and 'ERROR:' not in output, output
    assert 'READABLE_ORIENTATION_OK' in output, output
    report = json.loads((project/'orientation-result.json').read_text('utf-8'))
    assert report['views']==6 and report['images']==24 and report['samples']==1680
    assert report['source_arrays_preserved'] and report['mirrored_controls_remained_mirrored']
    assert (project/'model.tscn').read_bytes()==scene and core.serialize(document)==before
