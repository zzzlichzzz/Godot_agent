"""Compare saved signal connections, handlers and code links through live MCP."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio
from tests.py.transfer_t1.test_write import physical


pytestmark = pytest.mark.needs_live


@pytest.mark.parametrize('packaged', [False, True], ids=['source', 'installed-exe'])
def test_connections_match_handlers_and_instance_paths(tmp_path, monkeypatch, packaged):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    executable = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', '')) if packaged else None
    if not godot.is_file() or (packaged and not executable.is_file()):
        pytest.skip('explicit Godot and installed EXE required; skip is not acceptance')

    project, profile = tmp_path / 'project', tmp_path / 'profile'
    project.mkdir()
    profile.mkdir()
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_CONFIG_HOME',
                'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'DOTNET_CLI_HOME'):
        monkeypatch.setenv(key, str(profile))
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'agent-config'))
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', str(godot))
    (project / 'project.godot').write_text(
        '[application]\nconfig/name="Connection analysis"\n', encoding='utf-8')
    (project / 'child.gd').write_text(
        'extends Node\nsignal ping\n\nfunc _ready() -> void:\n'
        '    call_deferred("_fire")\n\nfunc _fire() -> void:\n'
        '    emit_signal("ping")\n', encoding='utf-8')
    (project / 'receiver.gd').write_text(
        'extends Node\nvar handler: Callable = _on_ping\n\n'
        'func _on_ping() -> void:\n    print("HANDLED|" + name)\n\n'
        'func _ready() -> void:\n'
        '    $Emitter.ping.connect(_on_ping)\n'
        '    $Emitter.ping.connect(handler)\n', encoding='utf-8')
    (project / 'base.tscn').write_text(
        '[gd_scene load_steps=3 format=3]\n'
        '[ext_resource type="Script" path="res://receiver.gd" id="receiver"]\n'
        '[ext_resource type="Script" path="res://child.gd" id="child"]\n\n'
        '[node name="Base" type="Node"]\nscript = ExtResource("receiver")\n\n'
        '[node name="Emitter" type="Node" parent="."]\nscript = ExtResource("child")\n\n'
        '[connection signal="ping" from="Emitter" to="." method="_on_ping"]\n',
        encoding='utf-8')
    (project / 'assembly.tscn').write_text(
        '[gd_scene load_steps=2 format=3]\n'
        '[ext_resource type="PackedScene" path="res://base.tscn" id="base"]\n\n'
        '[node name="Assembly" type="Node"]\n\n'
        '[node name="First" parent="." instance=ExtResource("base")]\n\n'
        '[node name="Second" parent="." instance=ExtResource("base")]\n',
        encoding='utf-8')
    (project / 'missing.tscn').write_text(
        '[gd_scene format=3]\n'
        '[ext_resource type="Script" path="res://gone.gd" id="missing"]\n\n'
        '[node name="Missing" type="Node"]\nscript = ExtResource("missing")\n\n'
        '[connection signal="changed" from="." to="." method="_on_changed"]\n',
        encoding='utf-8')
    (project / 'probe.gd').write_text(
        'extends SceneTree\n\nfunc _initialize() -> void:\n'
        '    var scene: PackedScene = load("res://assembly.tscn")\n'
        '    var instance: Node = scene.instantiate()\n'
        '    root.add_child(instance)\n'
        '    await process_frame\n    quit()\n', encoding='utf-8')

    before = physical(project)
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log', executable)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25', capabilities={},
                   clientInfo={'name': 'connections regression', 'version': '1'})

        def call(path):
            reply = client.rpc('tools/call', name='connections',
                               arguments={'path': path, 'include_code': True})
            payload = json.loads(reply['content'][0]['text'])
            assert reply['isError'] is False and payload['ok'], payload
            return payload['result']

        result = call('res://assembly.tscn')
        saved = result['analysis']['saved']
        assert [(row['from'], row['to'], row['method'], row['handler_status'])
                for row in saved] == [
                    ('Assembly/First/Emitter', 'Assembly/First', '_on_ping', 'found'),
                    ('Assembly/Second/Emitter', 'Assembly/Second', '_on_ping', 'found')]
        assert all(row['source_scene'] == 'res://base.tscn' and
                   row['handler_source'] == 'res://receiver.gd' and
                   row['confidence'] == 'proven' for row in saved)

        code = result['analysis']['code']
        proven = {(row['from'], row['to'], row['method']) for row in code
                  if row['kind'] == 'connect' and row['method'] == '_on_ping'}
        assert proven == {
            ('Assembly/First/Emitter', 'Assembly/First', '_on_ping'),
            ('Assembly/Second/Emitter', 'Assembly/Second', '_on_ping')}
        assert {row['confidence'] for row in code
                if row['kind'] == 'connect' and row['method'] == 'handler'} == {'uncertain'}
        assert any(row['kind'] == 'emit' and row['source'] == 'res://child.gd'
                   for row in code)

        missing = call('res://missing.tscn')
        assert missing['analysis']['saved'][0]['handler_status'] == 'unknown'
        assert missing['analysis']['saved'][0]['confidence'] == 'uncertain'
        assert {'path': 'res://gone.gd', 'status': 'missing'} in missing['analysis']['sources']
    finally:
        client.close()
    assert physical(project) == before

    observed = subprocess.run(
        [str(godot), '--headless', '--path', str(project), '--script', 'res://probe.gd'],
        env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', timeout=60)
    assert observed.returncode == 0, observed.stdout
    assert 'HANDLED|First' in observed.stdout and 'HANDLED|Second' in observed.stdout
