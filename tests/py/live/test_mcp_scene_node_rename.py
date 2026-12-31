"""Verify node-rename preview references and the resulting scene in Godot."""
import base64
import json
import os
from pathlib import Path
import subprocess

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio
from tests.py.transfer_t1.test_write import physical


pytestmark = pytest.mark.needs_live


SCENE = '''[gd_scene load_steps=3 format=3]
[ext_resource type="Script" path="res://root.gd" id="1"]
[ext_resource type="Script" path="res://target.gd" id="2"]

[node name="Root" type="Node2D"]
script = ExtResource("1")

[node name="BranchA" type="Node2D" parent="."]
[node name="OldTarget" type="Node" parent="BranchA"]
script = ExtResource("2")

[node name="BranchB" type="Node2D" parent="."]
[node name="OldTarget" type="Node" parent="BranchB"]
script = ExtResource("2")

[connection signal="fired" from="BranchA/OldTarget" to="." method="_on_target_fired"]
'''

ROOT_SCRIPT = '''extends Node2D
var events: Array[String] = []
@onready var exact = $BranchA/OldTarget
@onready var exact_call = get_node("BranchA/OldTarget")
@onready var neighbor = get_node("BranchB/OldTarget")
@onready var ambiguous = find_child("OldTarget")

func _on_target_fired(label: String) -> void:
    events.append(label)
'''

TARGET_SCRIPT = '''extends Node
signal fired(label: String)

func trigger() -> void:
    fired.emit(name)
'''

PROBE = '''extends SceneTree

func _initialize() -> void:
    var packed: PackedScene = load("res://main.tscn")
    assert(packed != null)
    var scene: Node = packed.instantiate()
    root.add_child(scene)
    scene.get_node("BranchA/Renamed").trigger()
    scene.get_node("BranchB/OldTarget").trigger()
    assert(scene.events == ["Renamed"])
    print("RENAME_EVENTS|" + JSON.stringify(scene.events))
    quit()
'''


def _payload(reply):
    payload = json.loads(reply['content'][0]['text'])
    assert reply['isError'] == (not payload['ok']), payload
    return payload


def _write_text(path, text):
    path.write_bytes(text.replace('\r\n', '\n').replace('\r', '\n').encode('utf-8'))


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                         ids=['source', 'installed-exe'])
def test_node_rename_updates_exact_references_and_signal_target(
        tmp_path, monkeypatch, feedback_executable):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    executable = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', '')) if feedback_executable else None
    if not godot.is_file() or (feedback_executable and not executable.is_file()):
        pytest.skip('explicit Godot and installed EXE required; skip is not acceptance')

    project = tmp_path / 'project'
    profile = tmp_path / 'profile'
    project.mkdir()
    profile.mkdir()
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_CONFIG_HOME',
                'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'DOTNET_CLI_HOME'):
        monkeypatch.setenv(key, str(profile))
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'agent-config'))
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', str(godot))
    _write_text(project / 'project.godot',
                '[application]\nconfig/name="Node rename verification"\n')
    _write_text(project / 'main.tscn', SCENE)
    _write_text(project / 'root.gd', ROOT_SCRIPT)
    _write_text(project / 'target.gd', TARGET_SCRIPT)
    _write_text(project / 'probe.gd', PROBE)
    before = physical(project)
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log', executable)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25', capabilities={},
                   clientInfo={'name': 'Node rename verification', 'version': '1'})
        reply = client.rpc('tools/call', name='node_rename_preview', arguments={
            'path': 'res://main.tscn', 'node': 'BranchA/OldTarget', 'new_name': 'Renamed'})
        payload = _payload(reply)
        assert payload['ok'], payload
        result = payload['result']
        files = {item['path']: base64.b64decode(item['after_bytes']).decode('utf-8')
                 for item in result['files']}
        assert result['old_path'] == 'BranchA/OldTarget'
        assert result['new_path'] == 'BranchA/Renamed'
        assert 'from="BranchA/Renamed"' in files['res://main.tscn']
        assert 'from="BranchB/OldTarget"' not in files['res://main.tscn']
        assert '$BranchA/Renamed' in files['res://root.gd']
        assert 'get_node("BranchA/Renamed")' in files['res://root.gd']
        assert 'get_node("BranchB/OldTarget")' in files['res://root.gd']
        assert 'find_child("OldTarget")' in files['res://root.gd']
        assert physical(project) == before

        ambiguous = _payload(client.rpc(
            'tools/call', name='node_rename_preview', arguments={
                'path': 'res://main.tscn', 'node': 'OldTarget', 'new_name': 'Renamed'}))
        assert not ambiguous['ok'] and ambiguous['kind'] == 'invalid_input'
        assert physical(project) == before
    finally:
        client.close()

    for path, text in files.items():
        _write_text(project / path[6:], text)
    opened = subprocess.run(
        [str(godot), '--headless', '--editor', '--path', str(project), '--quit'],
        env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', timeout=90)
    assert opened.returncode == 0, opened.stdout
    ran = subprocess.run(
        [str(godot), '--headless', '--path', str(project), '--script', 'res://probe.gd'],
        env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', timeout=60)
    assert ran.returncode == 0, ran.stdout
    assert 'RENAME_EVENTS|["Renamed"]' in ran.stdout, ran.stdout
