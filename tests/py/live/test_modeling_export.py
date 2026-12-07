"""Real native serialization and clean-engine instantiation, no project scripts."""
import math
import os
import base64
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


def test_rigid_animation_clips_serialize_and_play_on_nested_parts(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file(): pytest.skip('requires actual Godot; skip is not acceptance')
    core = ModelingCore()
    doc, _ = core.apply(core.new('animated_controls'), [
        {'op':'upgrade_schema','version':6},
        {'op':'add','id':'controls','type':'group','position':[.2,0,0]},
        {'op':'add','id':'button','type':'cylinder','parent':'controls','position':[-.1,.1,0],
         'geometry':{'radius':.04,'height':.03,'segments':12}},
        {'op':'add','id':'stick','type':'cylinder','parent':'controls','position':[.1,.1,0],
         'geometry':{'radius':.025,'height':.12,'segments':10}},
        {'op':'animation_clip_set','clip':{
            'id':'button_press','name':'Button press','kind':'button_press','duration_seconds':.2,'loop':False,
            'tracks':[{'element_id':'button','keys':[
                {'time':0,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]},
                {'time':.08,'translation_delta':[0,-.06,0],'rotation_delta':[0,0,0,1]},
                {'time':.2,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]}]}]}},
        {'op':'animation_clip_set','clip':{
            'id':'joystick_tilt','name':'Joystick tilt','kind':'joystick_tilt','duration_seconds':.2,'loop':False,
            'tracks':[{'element_id':'stick','keys':[
                {'time':0,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]},
                {'time':.1,'translation_delta':[0,0,0],
                 'rotation_delta':[0,0,math.sin(.1),math.cos(.1)]},
                {'time':.2,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]}]}]}}
    ], 'controls')
    spec = core.export_spec(doc)
    scene = ModelingScene().serialize(spec)
    assert spec['schema_version'] == 5 and scene == ModelingScene().serialize(spec)
    project = tmp_path/'animated'; project.mkdir()
    (project/'project.godot').write_text('config_version=5\n','utf-8')
    (project/'model.tscn').write_bytes(scene)
    (project/'verify.gd').write_text('''extends SceneTree
func _initialize():
    var root = load("res://model.tscn").instantiate()
    get_root().add_child(root)
    var player = root.get_node("AnimationPlayer")
    assert(player.has_animation_library(""))
    assert(player.has_animation("button_press"))
    assert(player.has_animation("joystick_tilt"))
    var button = root.get_node("Group__controls/_frame/Cylinder__button")
    var button_home = button.position
    player.play("button_press")
    player.advance(.08)
    assert(button.position.distance_to(button_home + Vector3(0,-.06,0)) < .001)
    player.stop()
    var stick = root.get_node("Group__controls/_frame/Cylinder__stick")
    player.play("joystick_tilt")
    player.advance(.1)
    assert(abs(stick.rotation.z-.2) < .01)
    player.stop()
    root.free()
    print("MODELING_RIGID_ANIMATION_OK")
    quit()
''','utf-8')
    result = subprocess.run([godot,'--headless','--path',str(project),'--script','verify.gd','--quit-after','120'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=40)
    (tmp_path/'godot-animation.log').write_text(result.stdout+'\n'+result.stderr,'utf-8')
    assert result.returncode == 0 and 'MODELING_RIGID_ANIMATION_OK' in result.stdout and 'SCRIPT ERROR' not in result.stderr, result.stdout+result.stderr


def test_native_serializer_refuses_animation_under_scaled_ancestor():
    from python.kernel.errors import AppError
    core = ModelingCore()
    document, _ = core.apply(core.new('scaled_animation_target'), [
        {'op':'upgrade_schema','version':6},
        {'op':'add','id':'arm','type':'group','basis':[2,0,0,0,1,0,0,0,1]},
        {'op':'add','id':'button','type':'box','parent':'arm'}], 'scaled-parent')
    spec = core.export_spec(document)
    spec['animations'] = [{'id':'press','name':'Press','kind':'button_press','duration_seconds':.1,'loop':False,
        'tracks':[{'element_id':'button','keys':[
            {'time':0,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]},
            {'time':.1,'translation_delta':[0,-.01,0],'rotation_delta':[0,0,0,1]}]}]}]
    with pytest.raises(AppError):
        ModelingScene().serialize(spec)


def test_glb_imports_in_godot_and_plays_rigid_button_clip_with_embedded_png(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file():
        pytest.skip('requires actual Godot; skip is not acceptance')
    from python.formats.glb import encode
    from python.formats.png import encode as encode_png

    core = ModelingCore()
    document, _ = core.apply(core.new('arcade_glb'), [
        {'op':'upgrade_schema','version':6},
        {'op':'add','id':'controls','type':'group','position':[.2,0,0]},
        {'op':'add','id':'body','type':'box','parent':'controls','position':[0,.8,0],
         'geometry':{'size':[1,.8,.5]}},
        {'op':'add','id':'button','type':'cylinder','parent':'controls','position':[.1,1.2,0],
         'geometry':{'radius':.05,'height':.04,'segments':12}},
        {'op':'material_texture','id':'default','texture':{
            'path':'res://art/panel.png','source':None,'filter':'nearest','repeat':True}},
        {'op':'animation_clip_set','clip':{
            'id':'button_press','name':'Button press','kind':'button_press','duration_seconds':.2,
            'loop':False,'tracks':[{'element_id':'button','keys':[
                {'time':0,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]},
                {'time':.1,'translation_delta':[0,-.02,0],'rotation_delta':[0,0,0,1]},
                {'time':.2,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]}]}]}},
    ], 'glb-live')
    png = encode_png(2,2,bytes([240,40,20,255,20,40,240,255]*2))
    spec = core.export_spec(document)
    (button_name,) = [row['name'] for row in spec['elements'] if row['id']=='button']
    glb = encode(spec,{'res://art/panel.png':png})
    project = tmp_path/'clean-glb-project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n','utf-8')
    (project/'model.glb').write_bytes(glb)
    (project/'verify.gd').write_text('''extends SceneTree
func _initialize():
    var document = GLTFDocument.new()
    var state = GLTFState.new()
    assert(document.append_from_file("res://model.glb", state) == OK)
    var root = document.generate_scene(state)
    assert(root != null)
    get_root().add_child(root)
    var player = root.find_child("AnimationPlayer", true, false)
    assert(player != null and player.has_animation("Button press"))
    var button = root.find_child("'''+button_name+'''", true, false)
    assert(button != null)
    var home = button.position
    player.play("Button press")
    player.advance(.1)
    assert(button.position.distance_to(home + Vector3(0,-.02,0)) < .002)
    var textured = false
    for node in root.find_children("*", "MeshInstance3D", true, false):
        for surface in range(node.mesh.get_surface_count()):
            var material = node.mesh.surface_get_material(surface) as StandardMaterial3D
            if material != null and material.albedo_texture != null:
                textured = material.albedo_texture.get_width() == 2
    assert(textured)
    root.free()
    print("MODELING_GLB_IMPORT_PLAYBACK_OK")
    quit()
''','utf-8')
    result = subprocess.run([godot,'--headless','--path',str(project),'--script','verify.gd','--quit-after','120'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=40)
    (tmp_path/'godot-glb.log').write_text(result.stdout+'\n'+result.stderr,'utf-8')
    assert result.returncode == 0 and 'MODELING_GLB_IMPORT_PLAYBACK_OK' in result.stdout and 'SCRIPT ERROR' not in result.stderr, result.stdout+result.stderr


def test_native_glb_preview_summary_is_bounded_and_rejects_bad_structure(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file():
        pytest.skip('requires actual Godot; skip is not acceptance')
    from python.formats.glb import encode
    core = ModelingCore()
    document, _ = core.apply(core.new('preview_probe'), [
        {'op':'add','id':'body','type':'box','geometry':{'size':[1,1,1]}}], 'preview')
    raw = encode(core.export_spec(document), {})
    project = tmp_path/'preview-probe'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', 'utf-8')
    shutil.copyfile(ROOT/'editor/native/modeling/publication_bytes.gd', project/'publication_bytes.gd')
    (project/'verify.gd').write_text('''extends SceneTree
const Bytes = preload("res://publication_bytes.gd")
func _initialize():
    var raw = Marshalls.base64_to_raw("'''+base64.b64encode(raw).decode('ascii')+'''")
    var summary: String = Bytes.glb_summary(raw)
    assert(summary.begins_with("GLB 2.0 bounded summary"))
    assert(summary.contains("Elements: 1") and summary.contains("Materials: 1"))
    var invalid: String = Bytes.glb_summary(PackedByteArray([103,108,84,70,2]))
    assert(not invalid.begins_with("GLB 2.0"))
    var bounded: String = Bytes.binary(raw)
    assert(bounded.contains("Первые 64 bytes в HEX"))
    assert(bounded.length() < 256)
    print("MODELING_GLB_PREVIEW_SUMMARY_OK")
    quit()
''', 'utf-8')
    result = subprocess.run([godot,'--headless','--path',str(project),'--script','verify.gd','--quit-after','120'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=40)
    (tmp_path/'godot-glb-preview.log').write_text(result.stdout+'\n'+result.stderr,'utf-8')
    assert result.returncode == 0 and 'MODELING_GLB_PREVIEW_SUMMARY_OK' in result.stdout and 'SCRIPT ERROR' not in result.stderr, result.stdout+result.stderr


@pytest.mark.parametrize('kind,geometry,uv_count,expected_u,expected_v', [
    ('box', dict(size=[2, 1, .5]), 24, 2.0, 1.0),
    ('cylinder', dict(radius=.5, height=2, segments=8), 50,
     8*.5*2*math.sin(math.pi/8), 2.0)])
def test_textured_model_keeps_native_external_png_and_meter_uvs(
        tmp_path, kind, geometry, uv_count, expected_u, expected_v):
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
    var uvs = mesh.surface_get_arrays(0)[Mesh.ARRAY_TEX_UV]
    assert(uvs.size()==EXPECTED_UVS)
    var max_u = 0.0
    var max_v = 0.0
    for uv in uvs:
        max_u = max(max_u, uv.x)
        max_v = max(max_v, uv.y)
    assert(abs(max_u - EXPECTED_U) < 0.0001)
    assert(abs(max_v - EXPECTED_V) < 0.0001)
    var material = mesh.surface_get_material(0)
    assert(material.albedo_texture is Texture2D)
    assert(material.albedo_texture.resource_path=="res://pixel.png")
    assert(material.albedo_texture.get_image().get_pixel(0,0).r>.99)
    scene.free()
    print("TEXTURED_MODEL_OK")
    quit()
'''.replace('EXPECTED_UVS', str(uv_count)).replace('EXPECTED_U', str(expected_u)).replace('EXPECTED_V', str(expected_v)), 'utf-8')
    imported = subprocess.run([godot, '--headless', '--editor', '--path', str(project), '--import'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    assert imported.returncode == 0, imported.stdout+imported.stderr
    probe = subprocess.run([godot, '--headless', '--path', str(project), '--script', 'verify.gd'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40)
    assert probe.returncode == 0 and 'TEXTURED_MODEL_OK' in probe.stdout and 'SCRIPT ERROR' not in probe.stderr, probe.stdout+probe.stderr


def test_valid_large_meter_uvs_round_trip_through_native_serializer(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file(): pytest.skip('requires actual Godot; not acceptance')
    from python.formats.png import encode
    core = ModelingCore()
    document, _ = core.apply(core.new('large_uv', 'Large UV'), [
        dict(op='add', id='scaled', type='group', basis=[2,0,0,0,1,0,0,0,1]),
        dict(op='add', id='body', type='box', parent='scaled', geometry=dict(size=[1_000_000,1,1])),
        dict(op='material_texture', id='default', texture=dict(
            path='res://pixel.png', source=None, filter='nearest', repeat=True)),
    ], 'large-uv')
    spec = core.export_spec(document)
    mesh = next(row['mesh'] for row in spec['elements'] if row['type'] == 'box')
    assert max(uv[0] for uv in mesh['uvs']) == 2_000_000
    scene = ModelingScene().serialize(spec)
    project = tmp_path/'large'; project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', 'utf-8')
    (project/'pixel.png').write_bytes(encode(2, 2, bytes([255, 0, 0, 255])*4))
    (project/'model.tscn').write_bytes(scene)
    (project/'verify.gd').write_text('''extends SceneTree
func _initialize():
    var root = load("res://model.tscn").instantiate()
    var meshes = root.find_children("*","MeshInstance3D",true,false)
    assert(meshes.size()==1)
    var uvs = meshes[0].mesh.surface_get_arrays(0)[Mesh.ARRAY_TEX_UV]
    var max_u = 0.0
    for uv in uvs: max_u = max(max_u, uv.x)
    assert(abs(max_u-2000000.0)<0.1)
    root.free()
    print("LARGE_METER_UV_OK")
    quit()
''', 'utf-8')
    imported = subprocess.run([godot, '--headless', '--editor', '--path', str(project), '--import'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    assert imported.returncode == 0, imported.stdout+imported.stderr
    probe = subprocess.run([godot, '--headless', '--path', str(project), '--script', 'verify.gd'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40)
    assert probe.returncode == 0 and 'LARGE_METER_UV_OK' in probe.stdout, probe.stdout+probe.stderr


def test_multiple_materials_share_external_png_without_placeholder_or_property_loss(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file(): pytest.skip('requires actual Godot; not acceptance')
    from python.formats.png import encode
    core = ModelingCore()
    operations = []
    for index, color in enumerate(([1, .2, .3, 1], [.3, 1, .2, .4], [.2, .3, 1, 1])):
        id_ = f'm{index}'
        operations.extend([
            dict(op='material_add', material=dict(id=id_, name=id_, color=color,
                 metallic=.1*index, roughness=.5+.1*index)),
            dict(op='material_texture', id=id_, texture=dict(path='res://shared.png',
                 source=None, filter='linear' if index == 1 else 'nearest', repeat=True)),
            dict(op='add', id=id_, type='box', material=id_, position=[index*2, 0, 0]),
        ])
    document, _ = core.apply(core.new('shared_texture'), operations, 'setup')
    before = core.serialize(document)
    scene = ModelingScene().serialize(core.export_spec(document))
    assert b'PlaceholderTexture2D' not in scene, 'Every material must retain the external PNG reference'
    assert scene.count(b'path="res://shared.png"') == 1
    assert core.serialize(document) == before
    project = tmp_path/'shared'; project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', 'utf-8')
    (project/'shared.png').write_bytes(encode(2, 2, bytes([90, 140, 220, 255])*4))
    (project/'model.tscn').write_bytes(scene)
    (project/'verify.gd').write_text('''extends SceneTree
func _initialize():
    var root = load("res://model.tscn").instantiate()
    var materials = {}
    for mesh in root.find_children("*","MeshInstance3D",true,false):
        materials[mesh.get_parent().get_meta("gamodel_id")] = mesh.mesh.surface_get_material(0)
    assert(materials.size() == 3)
    var colors = [Color(1,.2,.3,1),Color(.3,1,.2,.4),Color(.2,.3,1,1)]
    var texture = materials.m0.albedo_texture
    assert(texture.get_image() != null)
    assert(texture.resource_path == "res://shared.png")
    for index in range(3):
        var mat = materials["m" + str(index)]
        assert(mat.albedo_texture == texture)
        assert(mat.albedo_color.is_equal_approx(colors[index]))
        assert(is_equal_approx(mat.metallic,.1*index))
        assert(is_equal_approx(mat.roughness,.5+.1*index))
        assert(mat.texture_filter == (BaseMaterial3D.TEXTURE_FILTER_LINEAR if index == 1 else BaseMaterial3D.TEXTURE_FILTER_NEAREST))
        assert(mat.transparency == (BaseMaterial3D.TRANSPARENCY_ALPHA if index == 1 else BaseMaterial3D.TRANSPARENCY_DISABLED))
        assert(mat.texture_repeat)
        if index > 0: assert(mat != materials.m0)
    root.free()
    print("SHARED_MODEL_TEXTURE_OK")
    quit()
''', 'utf-8')
    for args in (['--headless', '--editor', '--import'], ['--headless', '--script', 'verify.gd', '--quit-after', '120']):
        result = subprocess.run([godot, '--path', str(project)]+args, capture_output=True,
            text=True, encoding='utf-8', errors='replace', timeout=60)
        output = result.stdout+result.stderr
        assert result.returncode == 0 and 'SCRIPT ERROR' not in output and 'Parse Error' not in output, output
    assert 'SHARED_MODEL_TEXTURE_OK' in output, output
    assert (project/'model.tscn').read_bytes() == scene
