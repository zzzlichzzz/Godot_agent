"""ADR-0113: a script reference never gives the preview engine project code."""
from pathlib import Path

import pytest

from python.kernel.errors import AppError
from python.formats.gdscript.overlay_interface import project_interface
from tests.py.security.test_t1_overlay_security import fixture as script_free_fixture


def fixture(tmp_path):
    adapter, project, calls = script_free_fixture(tmp_path)
    adapter.script_interface = project_interface
    return adapter, project, calls


def request():
    return dict(action='create_scene', scene='res://game.tscn',
                root=dict(name='Game', type='Node2D', script='res://game.gd'), operations=[])


def test_only_inert_interface_reaches_the_engine(tmp_path):
    adapter, project, _ = fixture(tmp_path)
    source = (b'extends Node2D\nconst Actor = preload("res://actor.gd")\n'
              b'@export var actor: Actor\n@export var label: Label = null\n@export var speed: float = 320.0\n'
              b'@export var tint: Color\nsignal finished(score: int, reason: String)\n'
              b'func _on_finished(score: int, reason: String = ""):\n\tpass\n'
              b'var canary = FileAccess.open("res://PRIVATE_CANARY", FileAccess.WRITE)\n'
              b'func _ready():\n\tOS.set_environment("PRIVATE_CANARY", "yes")\n')
    (project/'game.gd').write_bytes(source)
    (project/'actor.gd').write_bytes(b'@tool\nextends Node2D\nstatic var value = OS.execute("PRIVATE_CANARY", [])\n')
    observed = []
    def inspect(argv, **_):
        scratch = Path(argv[argv.index('--path')+1])
        projected = (scratch/'game.gd').read_text('utf-8')
        assert 'extends Node2D' in projected and '@export var speed: float = 320.0' in projected
        assert '@export var tint: Color = Color(0, 0, 0, 1)' in projected
        assert '@export var actor: Node2D = null' in projected and '@export var label: Label = null' in projected
        assert 'preload' not in projected and not (scratch/'actor.gd').exists()
        assert 'signal finished(_p0, _p1)' in projected
        assert 'func _on_finished(_p0, _p1 = null):' in projected
        assert all(word not in projected for word in ('PRIVATE_CANARY', 'FileAccess', 'OS.', '_ready', 'canary'))
        observed.append(projected)
        return type('Result', (), dict(returncode=1))()
    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'unavailable' and len(observed) == 1
    assert (project/'game.gd').read_bytes() == source


@pytest.mark.parametrize('source', [
    '@tool\nextends Node2D\n',
    'extends "res://base.gd"\n',
    'extends ProjectClass\n',
    'extends ProjectClass\n@export var unsafe: ProjectClass\n',
    'extends Node2D\n@export var speed = dangerous()\n',
    'extends Node2D\n@export var speed: float:\n\tget: return 1.0\n',
    'extends Node2D\n@export var actor: Node2D = Node2D.new()\n',
    'extends Node2D\n@export var actor: Node2D:\n\tget: return null\n',
])
def test_unsupported_script_interface_refuses_before_engine(tmp_path, source):
    adapter, project, calls = fixture(tmp_path)
    (project/'game.gd').write_text(source, encoding='utf-8')
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize(('path', 'contents'), [
    ('addons/protected/actor.gd', 'extends Node2D'),
    ('actor.gd', 'extends Resource'),
    ('actor.gd', 'extends "res://parent.gd"'),
])
def test_unsupported_export_type_alias_refuses_before_engine(tmp_path, path, contents):
    adapter, project, calls = fixture(tmp_path)
    alias_source = project/path
    alias_source.parent.mkdir(parents=True, exist_ok=True)
    alias_source.write_text(contents+'\n', encoding='utf-8')
    (project/'game.gd').write_text('extends Node2D\nconst Actor = preload("res://'+path+'")\n'
                                   '@export var actor: Actor\n', encoding='utf-8')
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'denied' and not calls


def test_scripted_resource_is_still_denied(tmp_path):
    adapter, project, calls = fixture(tmp_path)
    (project/'game.gd').write_text('extends Resource\n', encoding='utf-8')
    (project/'data.tres').write_text('[gd_resource type="Resource" format=3]\n'
        '[ext_resource type="Script" path="res://game.gd" id="1"]\n[resource]\nscript = ExtResource("1")\n', encoding='utf-8')
    with pytest.raises(AppError) as caught:
        adapter.prepare(dict(action='edit_resource', resource='res://data.tres', operations=[]))
    assert caught.value.kind == 'denied' and not calls


def _place_level(*operations):
    return dict(action='create_scene', scene='res://composed.tscn', root=dict(name='Root', type='Node2D'),
                operations=[dict(op='instantiate_scene', parent='.', name='Placed', source_scene='res://level.tscn'),
                            *operations])


@pytest.mark.parametrize('saved', [False, True], ids=['new', 'saved'])
def test_instance_property_override_does_not_relax_script_isolation(tmp_path, saved):
    adapter, project, calls = fixture(tmp_path)
    (project/'game.gd').write_bytes(b'@tool\nextends Node2D\n@export var speed := 6.0\n')
    (project/'level.tscn').write_bytes(b'[gd_scene format=3]\n'
        b'[ext_resource type="Script" path="res://game.gd" id="1"]\n'
        b'[node name="Level" type="Node2D"]\n'
        b'[node name="Interior" type="Node2D" parent="."]\nscript = ExtResource("1")\n')
    change = dict(op='set_node_property', node='Placed/Interior', property='speed',
                  value=dict(type='float', value=7.5))
    if saved:
        (project/'composed.tscn').write_bytes(b'[gd_scene format=3]\n'
            b'[ext_resource type="PackedScene" path="res://level.tscn" id="1"]\n'
            b'[node name="Root" type="Node2D"]\n'
            b'[node name="Placed" parent="." instance=ExtResource("1")]\n')
        action = dict(action='edit_scene', scene='res://composed.tscn', operations=[change])
    else:
        action = _place_level(change)
    before = {p.name: p.read_bytes() for p in project.iterdir() if p.is_file()}
    with pytest.raises(AppError) as caught:
        adapter.prepare(action)
    assert caught.value.kind == 'denied' and not calls
    assert {p.name: p.read_bytes() for p in project.iterdir() if p.is_file()} == before


def test_opaque_instance_does_not_copy_the_source_or_its_dependencies(tmp_path):
    adapter, project, calls = fixture(tmp_path)
    scene = (b'[gd_scene format=3]\n[ext_resource type="Resource" path="res://catalog.tres" id="1"]\n'
             b'[ext_resource type="Shader" path="res://shaders/stone.gdshader" id="2"]\n'
             b'[node name="Original" type="Node2D"]\nmetadata/catalog = ExtResource("1")\n')
    (project/'level.tscn').write_bytes(scene)
    (project/'catalog.tres').write_bytes(b'[gd_resource type="Resource" format=3]\n'
                                        b'[ext_resource type="Script" path="res://game.gd" id="1"]\n'
                                        b'[resource]\nscript = ExtResource("1")\n')
    (project/'game.gd').write_bytes(b'@tool\nextends Resource\n')
    shaders = project/'shaders'
    shaders.mkdir()
    (shaders/'stone.gdshader').write_bytes(b'shader_type canvas_item;\n#include "shared.gdshaderinc"\n')
    (shaders/'shared.gdshaderinc').write_bytes(b'#include "res://layout.gdshaderinc"\n')
    (project/'layout.gdshaderinc').write_bytes(b'const float SCALE = 1.0;\n')
    runner = adapter.runner
    observed = []

    def inspect(argv, **options):
        scratch = Path(argv[argv.index('--path')+1])
        stub = (scratch/'level.tscn').read_bytes()
        assert b'type="Node2D"' in stub and b'Original' not in stub and b'ExtResource' not in stub
        assert not (scratch/'catalog.tres').exists() and not (scratch/'game.gd').exists()
        assert not (scratch/'shaders').exists() and not (scratch/'layout.gdshaderinc').exists()
        observed.append(stub)
        return runner(argv, **options)

    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(_place_level())
    assert caught.value.kind == 'unavailable' and len(observed) == len(calls) == 1
    assert (project/'level.tscn').read_bytes() == scene and not (project/'composed.tscn').exists()

    # Changing the placed instance must not validate properties against the placeholder.
    touch_instance = dict(op='set_node_property', node='Placed', property='visible', value={'type': 'bool', 'value': False})
    with pytest.raises(AppError) as caught:
        adapter.prepare(_place_level(touch_instance))
    assert caught.value.kind == 'denied' and len(calls) == 1


@pytest.mark.parametrize(('header', 'link_only'), [
    ('addons/protected/layout.gdshaderinc', True),
    ('layout.gdshaderinc', False),
])
def test_shader_include_stays_policy_checked_and_snapshot_only(tmp_path, header, link_only):
    adapter, project, calls = fixture(tmp_path)
    (project/'level.tscn').write_bytes(b'[gd_scene format=3]\n'
        b'[ext_resource type="Shader" path="res://stone.gdshader" id="1"]\n[node name="Level" type="Node2D"]\n')
    (project/'stone.gdshader').write_text('shader_type canvas_item;\n#include "'+header+'"\n', encoding='utf-8')
    include_file = project/header
    include_file.parent.mkdir(parents=True, exist_ok=True)
    include_file.write_bytes(b'const float SCALE = 1.0;\n')
    action = _place_level() if link_only else dict(action='edit_scene', scene='res://level.tscn', operations=[])
    with pytest.raises(AppError) as caught:
        adapter.prepare(action)
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('attrs', [
    b'path="res://addons/protected/behavior.gd" id="1"',
    b'path="res://../outside/behavior.gd" id="1"',
    b'path="res://esc\\u0061ped.gd" id="1"',
    b'uid="uid://bc0srd1urk0p7" id="1"',
])
def test_opaque_instance_rejects_unsafe_or_unresolved_dependencies(tmp_path, attrs):
    adapter, project, calls = fixture(tmp_path)
    (project/'level.tscn').write_bytes(b'[gd_scene format=3]\n[ext_resource type="Script" ' + attrs +
                                      b']\n[node name="Original" type="Node2D"]\nscript = ExtResource("1")\n')
    with pytest.raises(AppError) as caught:
        adapter.prepare(_place_level())
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('root_body,link_body', [
    (b'', b'position = Vector2(3, 4)\n'),
    (b'metadata/prefab = ExtResource("1")\n', b''),
    (b'metadata/node = NodePath(\n"Placed"\n)\n', b''),
    (b'', b'[node name="Extension" type="Node" parent="Placed/Slot"]\n'),
    (b'', b'[connection signal="ready" from="Placed" to="." method="_ready"]\n'),
    (b'', b'[editable path="Placed"]\n'),
])
def test_saved_reference_that_requires_contents_does_not_use_placeholder(tmp_path, root_body, link_body):
    adapter, project, calls = fixture(tmp_path)
    (project/'game.gd').write_bytes(b'@tool\nextends Node2D\n')
    (project/'level.tscn').write_bytes(b'[gd_scene format=3]\n'
        b'[ext_resource type="Script" path="res://game.gd" id="1"]\n'
        b'[node name="Original" type="Node2D"]\nscript = ExtResource("1")\n')
    composition = (b'[gd_scene format=3]\n'
                   b'[ext_resource type="PackedScene" path="res://level.tscn" id="1"]\n'
                   b'[node name="Root" type="Node2D"]\n' + root_body +
                   b'[node name="Placed" parent="." instance=ExtResource("1")]\n' + link_body)
    (project/'composed.tscn').write_bytes(composition)
    with pytest.raises(AppError) as caught:
        adapter.prepare(dict(action='edit_scene', scene='res://composed.tscn', operations=[
            dict(op='add_node', name='Sibling', type='Node', parent='.')]))
    assert caught.value.kind == 'denied' and not calls
    assert (project/'composed.tscn').read_bytes() == composition


def test_saved_instance_cycle_is_not_hidden_by_placeholders(tmp_path):
    adapter, project, calls = fixture(tmp_path)
    for current, other in (('level', 'composed'), ('composed', 'level')):
        (project/(current+'.tscn')).write_text(
            '[gd_scene format=3]\n[ext_resource type="PackedScene" path="res://'+other+'.tscn" id="1"]\n'
            '[node name="Root" type="Node2D"]\n[node name="Placed" parent="." instance=ExtResource("1")]\n',
            encoding='utf-8')
    with pytest.raises(AppError) as caught:
        adapter.prepare(dict(action='edit_scene', scene='res://composed.tscn', operations=[
            dict(op='add_node', name='Sibling', type='Node', parent='.')]))
    assert caught.value.kind == 'invalid_input' and 'цикл' in str(caught.value) and not calls


def test_missing_interface_binding_refuses_without_running_engine(tmp_path):
    adapter, project, calls = script_free_fixture(tmp_path)
    (project/'game.gd').write_text('extends Node2D\n', encoding='utf-8')
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'unavailable' and not calls


@pytest.mark.parametrize('extension', ['GD', 'gD', 'Gd'])
def test_script_extension_alias_never_copies_original_source(tmp_path, extension):
    adapter, project, calls = fixture(tmp_path)
    (project/'level.tscn').write_bytes(b'[gd_scene format=3]\n'
        b'[ext_resource type="Shader" path="res://shader.gdshader" id="1"]\n'
        b'[node name="Root" type="Node"]\n')
    (project/'shader.gdshader').write_text('shader_type spatial;\n#include "res://game.'+extension+'"\n', encoding='utf-8')
    source = b'extends Node\nvar canary = FileAccess.open("res://PRIVATE_CANARY", FileAccess.WRITE)\n'
    (project/('game.'+extension)).write_bytes(source)
    with pytest.raises(AppError) as caught:
        adapter.prepare(dict(action='edit_scene', scene='res://level.tscn', operations=[]))
    assert caught.value.kind == 'denied' and not calls
    assert (project/('game.'+extension)).read_bytes() == source
