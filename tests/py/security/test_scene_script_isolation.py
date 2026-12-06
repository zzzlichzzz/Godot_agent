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
    source = (b'extends Node2D\n@export var speed: float = 320.0\n'
              b'@export var tint: Color\nsignal finished(score: int, reason: String)\n'
              b'func _on_finished(score: int, reason: String = ""):\n\tpass\n'
              b'var canary = FileAccess.open("res://PRIVATE_CANARY", FileAccess.WRITE)\n'
              b'func _ready():\n\tOS.set_environment("PRIVATE_CANARY", "yes")\n')
    (project/'game.gd').write_bytes(source)
    observed = []
    def inspect(argv, **_):
        scratch = Path(argv[argv.index('--path')+1])
        projected = (scratch/'game.gd').read_text('utf-8')
        assert 'extends Node2D' in projected and '@export var speed: float = 320.0' in projected
        assert '@export var tint: Color = Color(0, 0, 0, 1)' in projected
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
])
def test_unsupported_script_interface_refuses_before_engine(tmp_path, source):
    adapter, project, calls = fixture(tmp_path)
    (project/'game.gd').write_text(source, encoding='utf-8')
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
