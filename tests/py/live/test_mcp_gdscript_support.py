"""Trace Input Map, autoload, class_name and scene signal behavior through MCP ask."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio, physical


pytestmark = pytest.mark.needs_live


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                         ids=['source', 'installed-exe'])
def test_gdscript_input_map_autoload_class_and_scene_signal(
        tmp_path, monkeypatch, feedback_executable):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    if not godot.is_file():
        pytest.skip('explicit Godot binary required; skip is not acceptance')
    project = tmp_path / 'project'
    project.mkdir()
    profile = tmp_path / 'godot-profile'
    profile.mkdir()
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_CONFIG_HOME',
                'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'DOTNET_CLI_HOME'):
        monkeypatch.setenv(key, str(profile))
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'agent-config'))
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', str(godot))

    (project / 'project.godot').write_text('''config_version=5
[application]
config/name="GDScript support chain"
run/main_scene="res://main.tscn"
[autoload]
ActionBus="*res://action_bus.gd"
[input]
jump={"deadzone":0.2,"events":[]}
''', encoding='utf-8')
    (project / 'action_bus.gd').write_text('''extends Node
class_name ActionBusCore
signal activated(target: StringName)
func dispatch(target: StringName) -> void:
    activated.emit(target)
''', encoding='utf-8')
    (project / 'player_controller.gd').write_text('''extends RefCounted
class_name PlayerController
func route_control() -> void:
    var action := StringName("ju" + "mp")
    if Input.is_action_pressed(action):
        ActionBus.dispatch(&"door")
''', encoding='utf-8')
    (project / 'main.gd').write_text('''extends Node
var events: Array[String] = []
func _ready() -> void:
    ActionBus.activated.connect(_on_activated)
    Input.action_press(&"jump")
    PlayerController.new().route_control()
    Input.action_release(&"jump")
    print("OBSERVED:" + JSON.stringify(events))
    get_tree().quit()
func _on_activated(target: StringName) -> void:
    events.append(str(target))
''', encoding='utf-8')
    (project / 'main.tscn').write_text('''[gd_scene load_steps=2 format=3]
[ext_resource type="Script" path="res://main.gd" id="1_main"]
[node name="Main" type="Node"]
script = ExtResource("1_main")
''', encoding='utf-8')

    env = os.environ.copy()
    opened = subprocess.run([str(godot), '--headless', '--editor', '--path', str(project), '--quit'],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding='utf-8', errors='replace', timeout=60)
    assert opened.returncode == 0 and 'Parse Error' not in opened.stdout, opened.stdout
    run = subprocess.run([str(godot), '--headless', '--path', str(project)], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding='utf-8', errors='replace', timeout=45)
    assert run.returncode == 0 and 'OBSERVED:["door"]' in run.stdout, run.stdout
    assert 'SCRIPT ERROR' not in run.stdout and 'Parse Error' not in run.stdout, run.stdout

    before_ask = physical(project)
    client = Stdio(project, tmp_path / 'mcp-state', tmp_path / 'mcp.log', feedback_executable)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25', capabilities={},
                   clientInfo={'name': 'GDScript support chain', 'version': '1'})

        def ask(query):
            reply = client.rpc('tools/call', name='ask', arguments={'query': query})
            payload = json.loads(reply['content'][0]['text'])
            assert reply['isError'] is False and payload['ok'], payload
            return payload['result']

        input_map = ask('jump input')
        assert 'INPUT MAP' in input_map and '- jump' in input_map
        assert 'Неопределённое имя InputMap' in input_map
        assert 'res://player_controller.gd:5 (имя действия не определено)' in input_map

        class_map = ask('PlayerController')
        assert 'decl class_name' in class_map and 'res://player_controller.gd' in class_map
        autoload = ask('ActionBusCore')
        assert 'AUTOLOADS' in autoload and 'ActionBus -> res://action_bus.gd' in autoload
        assert 'decl class_name' in autoload and 'ActionBusCore' in autoload
        signal = ask('activated')
        assert 'SIGNALS' in signal and '(connect)' in signal and '(emit)' in signal
        assert 'res://main.gd' in signal and 'res://action_bus.gd' in signal
        assert physical(project) == before_ask
    finally:
        client.close()


def test_computed_action_without_a_literal_mapping_is_still_explicitly_uncertain(tmp_path):
    from python.modules.context.ask.domain import evidence

    answer = evidence.describe(
        frozenset({'jump', 'input'}), 8000,
        [('player.gd', 'func route():\n    if Input.is_action_pressed(action_name): pass\n')], False)
    assert 'Неопределённое имя InputMap' in answer
    assert 'res://player.gd:2 (имя действия не определено)' in answer
