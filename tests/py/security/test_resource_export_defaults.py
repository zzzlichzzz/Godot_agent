"""Native Resource defaults use inert same-path resources, not project content."""
from pathlib import Path

import pytest

from python.kernel.errors import AppError
from tests.py.security.test_scene_script_isolation import fixture, request


SOURCE = (b'extends Node2D\n@export var material: ShaderMaterial = preload("res://stone.tres")\n'
          b'var canary = FileAccess.open("res://PRIVATE_CANARY", FileAccess.WRITE)\n')
MATERIAL = (b'[gd_resource type="ShaderMaterial" format=3 uid="uid://ckep6400kwx34"]\n'
            b'[ext_resource type="Shader" path="res://stone.gdshader" id="1"]\n'
            b'[resource]\nshader = ExtResource("1")\nshader_parameter/opacity = 0.75\n')


def _fixture(tmp_path, source=SOURCE, material=MATERIAL):
    adapter, project, calls = fixture(tmp_path)
    (project / 'game.gd').write_bytes(source)
    (project / 'stone.tres').write_bytes(material)
    (project / 'stone.gdshader').write_bytes(b'shader_type canvas_item;\n#include "stone.gdshaderinc"\n')
    (project / 'stone.gdshaderinc').write_bytes(b'const float OPACITY = 0.75;\n')
    return adapter, project, calls


def test_resource_default_has_only_an_inert_same_path_witness(tmp_path):
    adapter, project, calls = _fixture(tmp_path)
    original = {p.name: p.read_bytes() for p in project.iterdir()}
    runner = adapter.runner

    def inspect(argv, **kwargs):
        scratch = Path(argv[argv.index('--path') + 1])
        assert (scratch / 'game.gd').read_bytes() == (
            b'extends Node2D\n@export var material: ShaderMaterial = preload("res://stone.tres")\n')
        inert = (scratch / 'stone.tres').read_bytes()
        assert b'type="ShaderMaterial"' in inert and b'uid="uid://ckep6400kwx34"' in inert
        assert b'[resource]' in inert and b'shader_parameter' not in inert and b'ExtResource' not in inert
        assert not (scratch / 'stone.gdshader').exists() and not (scratch / 'stone.gdshaderinc').exists()
        return runner(argv, **kwargs)

    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'unavailable' and len(calls) == 1
    assert {p.name: p.read_bytes() for p in project.iterdir()} == original


@pytest.mark.parametrize('tail', [b': Resource', b': ShaderMaterial = null', b': Material'])
def test_native_resource_without_preload_is_an_inert_null_slot(tmp_path, tail):
    adapter, _, calls = _fixture(tmp_path, b'extends Node2D\n@export var material' + tail + b'\n')
    runner = adapter.runner

    def inspect(argv, **kwargs):
        scratch = Path(argv[argv.index('--path') + 1])
        assert b' = null\n' in (scratch / 'game.gd').read_bytes()
        assert not (scratch / 'stone.tres').exists()
        return runner(argv, **kwargs)

    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'unavailable' and len(calls) == 1


def test_independently_loaded_default_keeps_strict_original_inputs(tmp_path):
    adapter, project, calls = _fixture(tmp_path)
    (project / 'stone.gdshader').write_bytes(b'shader_type canvas_item;\n')
    (project / 'level.tscn').write_bytes(b'[gd_scene format=3]\n'
        b'[ext_resource type="Script" path="res://game.gd" id="1"]\n'
        b'[ext_resource type="Material" path="res://stone.tres" id="2"]\n'
        b'[node name="Root" type="Node2D"]\nscript = ExtResource("1")\n'
        b'material = ExtResource("2")\n')
    runner = adapter.runner

    def inspect(argv, **kwargs):
        scratch = Path(argv[argv.index('--path') + 1])
        assert (scratch / 'stone.tres').read_bytes() == MATERIAL
        assert (scratch / 'stone.gdshader').read_bytes() == b'shader_type canvas_item;\n'
        return runner(argv, **kwargs)

    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(dict(action='edit_scene', scene='res://level.tscn', operations=[]))
    assert caught.value.kind == 'unavailable' and len(calls) == 1


def test_transitive_default_dependency_is_policy_checked_before_engine(tmp_path):
    adapter, project, calls = _fixture(tmp_path)
    (project / 'stone.gdshaderinc').write_bytes(b'#include "res://addons/private.gdshaderinc"\n')
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('tail', [
    b': ShaderMaterial = ShaderMaterial.new()',
    b': ShaderMaterial = load("res://stone.tres")',
    b': ShaderMaterial = preload("res://stone.tres").duplicate()',
    b': ShaderMaterial = preload(path)',
    b': ShaderMaterial = preload("res://stone.gd")',
    b': ShaderMaterial = preload("res://stone.res")',
    b': ShaderMaterial = preload("user://stone.tres")',
    b': ShaderMaterial = preload("res://../stone.tres")',
    b': ShaderMaterial = preload("res://addons/stone.tres")',
    b': ShaderMaterial = preload("res://stone\\u002etres")',
    b': ShaderMaterial = preload("res://stone.tres"):\n\tget: return null',
    b': GDScript = null', b': Script', b': ProjectMaterial = null',
])
def test_unsupported_resource_export_refuses_before_engine(tmp_path, tail):
    adapter, _, calls = _fixture(tmp_path, b'extends Node2D\n@export var material' + tail + b'\n')
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('material', [
    MATERIAL.replace(b'type="ShaderMaterial"', b'type="StandardMaterial3D"'),
    MATERIAL.replace(b'type="ShaderMaterial"', b'type="GDScript"'),
    MATERIAL.replace(b'type="ShaderMaterial"', b'type="ProjectMaterial"'),
    MATERIAL.replace(b'format=3', b'script_class="ProjectMaterial" format=3'),
    MATERIAL.replace(b'shader_parameter/opacity = 0.75', b'script = ExtResource("1")'),
    MATERIAL.replace(b'[resource]', b'[sub_resource type="ShaderMaterial" id="bait"]'),
])
def test_unproved_default_resource_never_reaches_engine(tmp_path, material):
    adapter, _, calls = _fixture(tmp_path, material=material)
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('source', [
    SOURCE.replace(b'extends Node2D', b'@tool\nextends Node2D'),
    SOURCE.replace(b'extends Node2D', b'extends "res://parent.gd"'),
    SOURCE + b'@export var material: ShaderMaterial\n',
    SOURCE.replace(b'@export var', b'const ShaderMaterial = preload("res://parent.gd")\n@export var'),
])
def test_resource_default_does_not_relax_other_script_guards(tmp_path, source):
    adapter, project, calls = _fixture(tmp_path, source)
    (project / 'parent.gd').write_bytes(b'extends Node2D\n')
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'denied' and not calls


def test_isolation_error_identifies_declaration_without_echoing_expression(tmp_path):
    source = b'extends Node2D\n@export var material: ShaderMaterial = PRIVATE_CANARY()\n'
    adapter, _, calls = _fixture(tmp_path, source)
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    error = caught.value
    assert error.kind == 'denied' and not calls
    assert error.details['script'] == 'res://game.gd' and error.details['line'] == 2
    assert error.details['declaration'] == 'material' and error.details['isolation_reason']
    assert 'res://game.gd' in error.message and 'material' in error.message and error.hint
    assert 'PRIVATE_CANARY' not in str(error.payload()) and str(tmp_path) not in str(error.payload())
