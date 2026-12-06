"""Roundtrip schema-5 editable surfaces through the real Godot scene serializer."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from python.modules.modeling.compiler.api import ModelCompiler
from python.modules.modeling.editor.app import ModelingCore
from python.substrate.engine.modeling_scene import ModelingScene

ROOT = Path(__file__).resolve().parents[3]


def two_face_mesh(prefix='m'):
    positions = [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1), (2, 0, 0), (2, 0, 1)]
    vertices = [dict(id=f'{prefix}v{i}', position=list(p)) for i, p in enumerate(positions)]
    faces = []
    for face_id, material, rows in (
        ('left', 'default', [(0, [0, 0]), (1, [1, 0]), (2, [1, 1]), (3, [0, 1])]),
        ('right', 'brass', [(1, [1, 0]), (4, [2, 0]), (5, [2, 1]), (2, [1, 1])]),
    ):
        faces.append(dict(id=f'{prefix}{face_id}', material=material, uv_island=f'{prefix}island',
            corners=[dict(id=f'{prefix}{face_id}c{i}', vertex=f'{prefix}v{vertex}', uv=uv)
                     for i, (vertex, uv) in enumerate(rows)]))
    return dict(vertices=vertices, faces=faces,
                uv_islands=[dict(id=f'{prefix}island', faces=[face['id'] for face in faces])])


def document(with_static_group=False):
    core = ModelingCore()
    source = core.new('editable-native')
    operations = [dict(op='upgrade_schema', version=5),
        dict(op='material_add', material=dict(id='brass', name='Brass', color=[.8, .5, .2, 1], metallic=.7, roughness=.3))]
    if with_static_group:
        operations += [dict(op='add', id='static', type='group'), dict(op='add', id='other', type='group'),
            dict(op='add', id='part_a', type='mesh', parent='static', geometry=two_face_mesh('a')),
            dict(op='add', id='part_b', type='mesh', parent='static', geometry=two_face_mesh('b')),
            dict(op='add', id='editable', type='mesh', parent='other', geometry=two_face_mesh('e'))]
    else:
        operations.append(dict(op='add', id='editable', type='mesh', geometry=two_face_mesh()))
    doc, _ = core.apply(source, operations, 'native-editable')
    spec = core.export_spec(doc)
    if with_static_group:
        spec = ModelCompiler().compile(core, doc, ['static'])
    return spec


@pytest.mark.needs_live
@pytest.mark.parametrize(('compiled', 'expected_schema', 'expected_mesh_nodes'), [(False, 3, 1), (True, 4, 2)])
def test_editable_polygon_schema_roundtrips_through_godot(tmp_path, compiled, expected_schema, expected_mesh_nodes):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot:
        pytest.skip('requires Godot 4.6.3 for the native serializer boundary')
    spec = document(compiled)
    assert spec['schema_version'] == expected_schema
    scene_bytes = ModelingScene().serialize(spec)
    (tmp_path / 'project.godot').write_text('config_version=5\n', encoding='utf-8')
    (tmp_path / 'model.tscn').write_bytes(scene_bytes)
    inspect = tmp_path / 'inspect.gd'
    inspect.write_text('''extends SceneTree
func _initialize() -> void:
    call_deferred("_inspect")
func _inspect() -> void:
    var packed := load("res://model.tscn") as PackedScene
    assert(packed != null, "Serialized editable model did not load.")
    var root := packed.instantiate()
    var queue: Array[Node] = [root]
    var meshes: Array[MeshInstance3D] = []
    while not queue.is_empty():
        var node: Node = queue.pop_front()
        if node is MeshInstance3D:
            meshes.append(node)
        queue.append_array(node.get_children())
    assert(meshes.size() == EXPECTED, "Unexpected editable/compiled mesh instance count.")
    assert(meshes.any(func(mesh): return mesh.mesh.get_surface_count() == 2), "Per-face materials were not serialized as surfaces.")
    for instance in meshes:
        assert(instance.mesh.get_surface_count() >= 1)
        for surface in instance.mesh.get_surface_count():
            var arrays: Array = instance.mesh.surface_get_arrays(surface)
            assert(not arrays[Mesh.ARRAY_VERTEX].is_empty() and not arrays[Mesh.ARRAY_TEX_UV].is_empty())
    print("EDITABLE_MESH_NATIVE_SERIALIZER_OK")
    root.free()
    quit()
'''.replace('EXPECTED', str(expected_mesh_nodes)), encoding='utf-8')
    env = dict(os.environ, APPDATA=str(tmp_path / 'roaming'), LOCALAPPDATA=str(tmp_path / 'local'))
    result = subprocess.run([godot, '--headless', '--path', str(tmp_path), '--script', str(inspect)],
        cwd=tmp_path, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90)
    output = result.stdout + result.stderr
    (tmp_path / 'godot.log').write_text(output, encoding='utf-8')
    assert result.returncode == 0 and 'EDITABLE_MESH_NATIVE_SERIALIZER_OK' in output, output
    assert not any(token in output for token in ('ERROR:', 'SCRIPT ERROR', 'Parse Error')), output


@pytest.mark.needs_live
@pytest.mark.parametrize('case', ['surfaces', 'picking'])
def test_native_viewport_preserves_face_materials_and_physics_provenance(tmp_path, case):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot:
        pytest.skip('requires Godot 4.6.3 for native viewport/physics')
    core = ModelingCore()
    geometry = two_face_mesh()
    # Interleave materials in source order. Render/physics order is material-grouped.
    geometry['vertices'] += [dict(id='extra'+str(i), position=p) for i, p in enumerate(
        [[3, 0, 0], [4, 0, 0], [3, 0, 1]])]
    geometry['faces'].append(dict(id='extra', material='default', uv_island='extra', corners=[
        dict(id='extrac'+str(i), vertex='extra'+str(i), uv=uv)
        for i, uv in enumerate([[0, 0], [1, 0], [0, 1]])]))
    geometry['uv_islands'].append(dict(id='extra', faces=['extra']))
    doc, _ = core.apply(core.new('viewport-mesh'), [dict(op='upgrade_schema', version=5),
        dict(op='material_add', material=dict(id='brass', name='Brass', color=[.8, .5, .2, 1], metallic=.7, roughness=.3)),
        dict(op='add', id='editable', type='mesh', position=[0, .25, 0], geometry=geometry)], 'viewport')
    row = core.meshes(doc, ['editable'])['meshes'][0]
    # Independent points inside the authored polygons, above their +Y fronts.
    fixture = dict(case=case, rows=[row], materials={m['id']: m for m in doc['materials']},
                   probes=[dict(point=[x, 2, .2], face=face) for x, face in
                           ((.2, 'mleft'), (1.2, 'mright'), (3.2, 'extra'))])
    (tmp_path/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    target = tmp_path/'addons/godot_agent/editor'
    shutil.copytree(ROOT/'editor/native', target/'native')
    (tmp_path/'fixture.json').write_text(json.dumps(fixture), encoding='utf-8')
    shutil.copy2(ROOT/'tests/godot/modeling/editable_mesh_viewport.gd', tmp_path/'probe.gd')
    env = dict(os.environ, APPDATA=str(tmp_path/'roaming'), LOCALAPPDATA=str(tmp_path/'local'))
    run = subprocess.run([godot, '--headless', '--path', str(tmp_path), '--script', 'res://probe.gd'],
                         cwd=tmp_path, env=env, capture_output=True, text=True, encoding='utf-8',
                         errors='replace', timeout=45)
    output = run.stdout+run.stderr
    (tmp_path/'godot.log').write_text(output, encoding='utf-8')
    assert run.returncode == 0 and 'EDITABLE_MESH_VIEWPORT_OK' in output, output
    assert not any(token in output for token in ('ERROR:', 'SCRIPT ERROR', 'Parse Error')), output
