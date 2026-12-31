"""Compare static scene provenance with a real saved and runtime Godot tree."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio, physical


pytestmark = pytest.mark.needs_live


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                         ids=['source', 'installed-exe'])
def test_scene_provenance_and_separate_runtime_tree(tmp_path, monkeypatch,
                                                    feedback_executable):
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

    (project / 'project.godot').write_text(
        'config_version=5\n[application]\nconfig/name="Scene provenance"\n',
        encoding='utf-8')
    (project / 'runtime.gd').write_text(
        'extends Node2D\n'
        'func _ready() -> void:\n'
        '    var node: Node2D = Node2D.new()\n'
        '    node.name = "RuntimeOnly"\n'
        '    add_child(node)\n', encoding='utf-8')
    base = (
        '[gd_scene load_steps=2 format=3]\n'
        '[ext_resource type="Script" path="res://runtime.gd" id="1"]\n'
        '[node name="Base" type="Node2D"]\n'
        'script = ExtResource("1")\n'
        '[node name="Inherited" type="Node2D" parent="." index="0"]\n'
        'position = Vector2(1, 2)\n')
    derived = (
        '[gd_scene load_steps=2 format=3]\n'
        '[ext_resource type="PackedScene" path="res://base.tscn" id="1"]\n'
        '[node name="Mounted" instance=ExtResource("1")]\n'
        '[editable path="Mounted"]\n'
        '[node name="Inherited" parent="." index="0"]\n'
        'position = Vector2(7, 9)\n'
        '[node name="AddedLocal" type="Node2D" parent="."]\n')
    (project / 'base.tscn').write_text(base, encoding='utf-8')
    (project / 'derived.tscn').write_text(derived, encoding='utf-8')
    (project / 'inspect.gd').write_text('''extends SceneTree
func _initialize() -> void:
    var packed: PackedScene = load("res://derived.tscn") as PackedScene
    assert(packed != null)
    var scene: Node = packed.instantiate()
    root.add_child(scene)
    await process_frame
    var inherited: Node2D = scene.get_node("Inherited") as Node2D
    print("TREE_RESULT|%s|%s|%s" % [
        str(scene.get_node_or_null("Inherited") != null),
        str(scene.get_node_or_null("AddedLocal") != null),
        str(scene.get_node_or_null("RuntimeOnly") != null)])
    print("OVERRIDE_RESULT|" + str(inherited.position))
    quit()
''', encoding='utf-8')

    env = os.environ.copy()
    opened = subprocess.run(
        [str(godot), '--headless', '--editor', '--path', str(project), '--quit'],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', timeout=90)
    assert opened.returncode == 0 and 'Parse Error' not in opened.stdout, opened.stdout

    before = physical(project)
    client = Stdio(project, tmp_path / 'mcp-state', tmp_path / 'mcp.log',
                   feedback_executable)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25', capabilities={},
                   clientInfo={'name': 'Scene provenance', 'version': '1'})
        reply = client.rpc('tools/call', name='scene', arguments={
            'path': 'res://derived.tscn', 'include_sources': True})
        payload = json.loads(reply['content'][0]['text'])
        assert reply['isError'] is False and payload['ok'], payload
        result = payload['result']
        nodes = {node['name']: node for node in result['nodes']}
        assert nodes['Mounted']['origin'] == 'instance'
        assert nodes['Mounted']['source'] == 'res://base.tscn'
        assert nodes['Inherited']['origin'] == 'inherited'
        assert nodes['Inherited']['change'] == 'override'
        assert nodes['Inherited']['source'] == 'res://base.tscn'
        assert nodes['Inherited']['overrides'] == [{
            'property': 'position', 'value': 'Vector2(7, 9)'}]
        assert nodes['AddedLocal']['origin'] == 'local'
        assert nodes['AddedLocal']['source'] == 'res://derived.tscn'
        assert result['provenance']['runtime'] == {
            'status': 'separate', 'tool': 'inspect_runtime', 'executed': False}
        assert 'RuntimeOnly' not in nodes
        assert physical(project) == before
    finally:
        client.close()

    run = subprocess.run(
        [str(godot), '--headless', '--path', str(project), '--script', 'res://inspect.gd'],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', timeout=60)
    assert run.returncode == 0, run.stdout
    assert 'TREE_RESULT|true|true|true' in run.stdout, run.stdout
    assert 'OVERRIDE_RESULT|(7.0, 9.0)' in run.stdout, run.stdout
    assert 'SCRIPT ERROR' not in run.stdout and 'Parse Error' not in run.stdout, run.stdout
