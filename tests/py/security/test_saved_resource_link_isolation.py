"""ADR-0141 does not relax the loaded-script or instance-interior boundary."""
from pathlib import Path

import pytest

from python.kernel.errors import AppError
from python.substrate.engine.overlay_links import check_saved_links, saved_links
from tests.py.security.test_scene_script_isolation import fixture


SOURCE = (b'@tool\nextends Node3D\n@export var sky_material: ShaderMaterial\n'
          b'@export var animate := true:\n\tset(value):\n\t\tanimate = value\n'
          b'var canary = FileAccess.open("res://PRIVATE_CANARY", FileAccess.WRITE)\n')
SCENE = (b'[gd_scene format=3]\n'
         b'[ext_resource type="PackedScene" path="res://sky.tscn" id="sky"]\n'
         b'[ext_resource type="Shader" path="res://sky.gdshader" id="shader"]\n'
         b'[sub_resource type="ShaderMaterial" id="Material_saved"]\n'
         b'resource_local_to_scene = true\nshader = ExtResource("shader")\n'
         b'shader_parameter/daylight = 0.75\n'
         b'[node name="Main" type="Node3D"]\n'
         b'[node name="Sky" parent="." unique_id=100 instance=ExtResource("sky")]\n'
         b'sky_material = SubResource("Material_saved")\n')
ACTION = dict(action='edit_scene', scene='res://main.tscn', operations=[
    dict(op='add_node', parent='.', name='Terrain', type='Node3D')])


def _fixture(tmp_path, source=SOURCE, scene=SCENE):
    adapter, project, calls = fixture(tmp_path)
    (project / 'main.tscn').write_bytes(scene)
    (project / 'sky.gd').write_bytes(source)
    (project / 'sky.tscn').write_bytes(b'[gd_scene format=3]\n'
        b'[ext_resource type="Script" path="res://sky.gd" id="1"]\n'
        b'[node name="Sky" type="Node3D"]\nscript = ExtResource("1")\n'
        b'[node name="Interior" type="Node3D" parent="."]\n')
    (project / 'sky.gdshader').write_bytes(b'shader_type spatial;\nuniform float daylight = 1.0;\n')
    return adapter, project, calls


def test_only_requested_resource_slot_reaches_engine(tmp_path):
    adapter, project, calls = _fixture(tmp_path)
    runner = adapter.runner
    def inspect(argv, **kwargs):
        scratch = Path(argv[argv.index('--path')+1])
        assert (scratch / 'sky.gd').read_bytes() == (
            b'extends Node3D\n@export var sky_material: ShaderMaterial = null\n')
        placeholder = (scratch / 'sky.tscn').read_bytes()
        assert b'path="res://sky.gd"' in placeholder and b'script = ExtResource(' in placeholder
        assert b'Interior' not in placeholder and b'PRIVATE_CANARY' not in placeholder
        assert (scratch / 'main.tscn').read_bytes() == SCENE
        return runner(argv, **kwargs)
    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'unavailable' and len(calls) == 1
    assert (project / 'sky.gd').read_bytes() == SOURCE


@pytest.mark.parametrize('source', [
    SOURCE.replace(b': ShaderMaterial\n', b': ShaderMaterial = null\n'),
    SOURCE.replace(b': ShaderMaterial\n', b': ShaderMaterial:\n\tget: return null\n'),
    SOURCE.replace(b': ShaderMaterial\n', b': GDScript\n'),
    SOURCE.replace(b': ShaderMaterial\n', b': StandardMaterial3D\n'),
    SOURCE.replace(b': ShaderMaterial\n', b': ProjectMaterial\n'),
    SOURCE.replace(b'extends Node3D', b'extends "res://base.gd"'),
    SOURCE.replace(b'extends Node3D', b'extends Resource'),
    SOURCE.replace(b'@export var sky_material', b'@export_storage var sky_material'),
    SOURCE + b'@export var sky_material: ShaderMaterial\n',
    b'@tool\nextends Node3D\nclass Inner:\n\t@export var sky_material: ShaderMaterial\n',
    b'@tool\nextends Node3D\nvar bait = "@export var sky_material: ShaderMaterial"\n',
    b'@tool\nextends Node3D\nconst ShaderMaterial = preload("res://base.gd")\n'
    b'@export var sky_material: ShaderMaterial\n',
])
def test_unproved_export_refuses_before_engine(tmp_path, source):
    adapter, _, calls = _fixture(tmp_path, source)
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('body', [
    b'animate = false\n',
    b'sky_material = ExtResource("shader")\n',
    b'sky_material = SubResource("missing")\n',
    b'sky_material = SubResource("Material_saved")\nsky_material = SubResource("Material_saved")\n',
    b'sky_material = SubResource(\n"Material_saved")\n',
])
def test_other_saved_bodies_keep_strict_loading(tmp_path, body):
    scene = SCENE.replace(b'sky_material = SubResource("Material_saved")\n', body)
    adapter, _, calls = _fixture(tmp_path, scene=scene)
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('change', [
    dict(op='set_node_property', node='Sky', property='visible', value=dict(type='bool', value=False)),
    dict(op='add_node', parent='Sky', name='Child', type='Node'),
    dict(op='add_node', parent='Sky/Interior', name='Child', type='Node'),
])
def test_touching_resource_instance_keeps_strict_loading(tmp_path, change):
    adapter, _, calls = _fixture(tmp_path)
    with pytest.raises(AppError) as caught:
        adapter.prepare(dict(ACTION, operations=[change]))
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('scene', [
    SCENE.replace(b'type="ShaderMaterial"', b'type="GDScript"'),
    SCENE.replace(b'shader_parameter/daylight = 0.75', b'other = SubResource("Nested")'),
    SCENE.replace(b'shader_parameter/daylight = 0.75', b'script = ExtResource("shader")'),
    SCENE.replace(b'shader_parameter/daylight = 0.75', b'other = [\n1, 2\n]'),
    SCENE.replace(b'shader_parameter/daylight = 0.75', b'shader = ExtResource("missing")'),
    SCENE.replace(b'shader_parameter/daylight = 0.75', b'shader = ExtResource("shader")'),
])
def test_unproved_local_resource_never_reaches_engine(tmp_path, scene):
    adapter, _, calls = _fixture(tmp_path, scene=scene)
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('root', [
    b'[gd_scene format=3]\n[node name="Sky" type="Node3D"]\n',
    b'[gd_scene format=3]\n[ext_resource type="PackedScene" path="res://base.tscn" id="1"]\n'
    b'[node name="Sky" instance=ExtResource("1")]\n',
])
def test_resource_override_needs_a_direct_scripted_root(tmp_path, root):
    adapter, project, calls = _fixture(tmp_path)
    (project / 'sky.tscn').write_bytes(root)
    (project / 'base.tscn').write_bytes(b'[gd_scene format=3]\n[node name="Base" type="Node3D"]\n')
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'denied' and not calls


def test_same_script_required_by_loaded_path_keeps_strict_refusal(tmp_path):
    adapter, _, calls = _fixture(tmp_path)
    action = dict(ACTION, operations=[*ACTION['operations'],
        dict(op='attach_script', node='Terrain', script='res://sky.gd')])
    with pytest.raises(AppError) as caught:
        adapter.prepare(action)
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('mutation', [
    lambda raw: raw.replace(b'sky_material = SubResource("Material_saved")\n', b''),
    lambda raw: raw.replace(b'shader_parameter/daylight = 0.75', b'shader_parameter/daylight = 0.0'),
    lambda raw: raw.replace(b'type="ShaderMaterial"', b'type="StandardMaterial3D"'),
    lambda raw: raw.replace(b'sky_material = ', b'other_material = '),
    lambda raw: raw.replace(b'path="res://sky.gdshader"', b'path="res://other.gdshader"'),
    lambda raw: raw.replace(b'resource_local_to_scene = true\n', b''),
])
def test_missing_or_modified_saved_resource_is_a_conflict(mutation):
    links = saved_links(ACTION, SCENE)
    assert links, 'the regression must exercise a retained resource link'
    with pytest.raises(AppError) as caught:
        check_saved_links(mutation(SCENE), links.values(), SCENE)
    assert caught.value.kind == 'conflict'


def test_serialized_resource_ids_and_added_defaults_are_not_identity():
    links = saved_links(ACTION, SCENE)
    assert links
    saved = SCENE.replace(b'Material_saved', b'Material_repacked').replace(
        b'resource_local_to_scene = true\n', b'resource_local_to_scene = true\nrender_priority = 0\n').replace(
        b'id="shader"', b'id="shader_repacked"').replace(b'ExtResource("shader")', b'ExtResource("shader_repacked")')
    check_saved_links(saved, links.values(), SCENE)
