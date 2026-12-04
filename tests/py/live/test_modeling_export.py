"""Real native serialization and clean-engine instantiation, no project scripts."""
import os
from pathlib import Path
import shutil
import subprocess
import pytest
from python.modules.modeling.editor.app import ModelingCore
from python.substrate.engine.modeling_scene import ModelingScene

ROOT = Path(__file__).resolve().parents[3]


def test_export_deterministic_scene_load_pivot_materials_and_local_meshes(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file():
        pytest.skip('requires explicit real Godot; skip is not acceptance')
    core = ModelingCore()
    document, _ = core.apply(core.new('chest', 'Untrusted [node script="res://evil.gd"]'), [
        dict(op='material_add',material=dict(id='blue',name='Blue',color=[.2,.4,.6,1],metallic=.25,roughness=.75)),
        dict(op='add',id='g',type='group',name='Group unique_id=123',position=[3,0,0],basis=[0,0,-2,0,1,0,3,0,0]),
        dict(op='add',id='body',type='box',parent='g',position=[0,.4,0],geometry=dict(size=[1.2,.6,.8])),
        dict(op='add',id='lid',type='box',parent='g',material='blue',position=[0,.75,0],geometry=dict(size=[1.2,.1,.8])),
        dict(op='pivot',id='lid',value=[0,-.05,.4]),
        dict(op='add',id='peg',type='cylinder',parent='g',geometry=dict(radius=.1,height=.2,segments=5)),
    ], 'setup')
    serializer = ModelingScene()
    before = core.serialize(document)
    scene = serializer.serialize(core.export_spec(document))
    assert scene == serializer.serialize(core.export_spec(document))
    assert before == core.serialize(document)
    assert b'ext_resource' not in scene and b' unique_id=123__g' in scene
    project = tmp_path/'clean-project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n','utf-8')
    (project/'model.tscn').write_bytes(scene)
    shutil.copyfile(ROOT/'tests/godot/modeling/export_roundtrip.gd',project/'verify.gd')
    result = subprocess.run([godot,'--headless','--path',str(project),'--script','verify.gd','--quit-after','120'],
                            capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=40)
    (tmp_path/'godot-export.log').write_text(result.stdout+'\n'+result.stderr,'utf-8')
    assert result.returncode == 0 and 'MODELING_EXPORT_OK' in result.stdout, result.stdout+result.stderr
    assert (project/'model.tscn').read_bytes() == scene


@pytest.mark.parametrize('kind,geometry,uv_count', [
    ('box', dict(size=[1, 1, 1]), 24),
    ('cylinder', dict(radius=.5, height=1, segments=8), 50)])
def test_textured_model_keeps_native_external_png_and_uvs(tmp_path, kind, geometry, uv_count):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file(): pytest.skip('requires actual Godot; not acceptance')
    from python.formats.png import encode
    core = ModelingCore()
    doc, _ = core.apply(core.new('textured', 'Textured'), [dict(op='add', id='body', type=kind, geometry=geometry),
        dict(op='material_texture', id='default', texture=dict(path='res://pixel.png', source=None, filter='nearest', repeat=True))], 'texture')
    scene = ModelingScene().serialize(core.export_spec(doc))
    assert b'[ext_resource type="Texture2D" path="res://pixel.png"' in scene, scene.decode('utf-8')
    assert b'PlaceholderTexture2D' not in scene and b'script =' not in scene
    project = tmp_path/'clean'; project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', 'utf-8')
    (project/'pixel.png').write_bytes(encode(2, 2, bytes([255, 0, 0, 255])*4))
    (project/'model.tscn').write_bytes(scene)
    (project/'verify.gd').write_text('''extends SceneTree
func _initialize():
    var scene = load("res://model.tscn").instantiate()
    var meshes = scene.find_children("*","MeshInstance3D",true,false)
    assert(meshes.size()==1)
    var mesh = meshes[0].mesh
    assert(mesh.surface_get_arrays(0)[Mesh.ARRAY_TEX_UV].size()==EXPECTED_UVS)
    var material = mesh.surface_get_material(0)
    assert(material.albedo_texture is Texture2D)
    assert(material.albedo_texture.resource_path=="res://pixel.png")
    assert(material.albedo_texture.get_image().get_pixel(0,0).r>.99)
    scene.free()
    print("TEXTURED_MODEL_OK")
    quit()
'''.replace('EXPECTED_UVS', str(uv_count)), 'utf-8')
    imported = subprocess.run([godot, '--headless', '--editor', '--path', str(project), '--import'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    assert imported.returncode == 0, imported.stdout+imported.stderr
    probe = subprocess.run([godot, '--headless', '--path', str(project), '--script', 'verify.gd'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40)
    assert probe.returncode == 0 and 'TEXTURED_MODEL_OK' in probe.stdout and 'SCRIPT ERROR' not in probe.stderr, probe.stdout+probe.stderr
