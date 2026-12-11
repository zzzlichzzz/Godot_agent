"""Reported MCP regressions over source-mode stdio and a disposable Godot project."""
import json
import os
from pathlib import Path

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio, physical


pytestmark = pytest.mark.needs_live
SCENE_OPS = {'add_node', 'set_node_property', 'attach_script', 'connect_signal', 'reparent_node'}


@pytest.fixture
def mcp(tmp_path, monkeypatch):
    if not Path(os.environ.get('GODOT_AGENT_GODOT_BIN', '')).is_file():
        pytest.skip('real Godot required')
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'project.godot').write_bytes(b'config_version=5\n[application]\nconfig/name="MCP feedback"\n')
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log')
    try:
        yield client, project
    finally:
        client.close()


def call(client, name, **arguments):
    reply = client.rpc('tools/call', name=name, arguments=arguments)
    payload = json.loads(reply['content'][0]['text'])
    assert reply['isError'] == (not payload['ok'])
    return payload


def ok(client, name, **arguments):
    payload = call(client, name, **arguments)
    assert payload['ok'], payload
    return payload['result']


def test_scene_plan_schema_and_preview(mcp):
    client, project = mcp
    (project / 'base.tscn').write_bytes(b'[gd_scene format=3]\n\n[node name="Base" type="Node2D"]\n')
    before = physical(project)
    tools = {tool['name']: tool for tool in client.rpc('tools/list')['tools']}
    schema = tools['assistant_plan']['inputSchema']['properties']['action']
    variants = {s['properties']['action']['enum'][0]: s for s in schema.get('oneOf', [])}
    add_node = dict(op='add_node', parent='.', name='Marker', type='Marker2D')
    for kind, path in [('create_scene', 'res://new.tscn'), ('edit_scene', 'res://base.tscn')]:
        action = dict(action=kind, scene=path, operations=[add_node])
        if kind == 'create_scene':
            action['root'] = dict(name='New', type='Node2D')
        plan = ok(client, 'assistant_plan', action=action)
        assert plan['state'] == 'PREPARED' and plan['diffs'][0]['path'] == path
        assert 'name="Marker"' in plan['diffs'][0]['after']
        assert physical(project) == before

        assert kind in variants, 'MCP does not describe the payload for ' + kind
        variant = variants[kind]
        assert set(variant['required']) == set(action)
        operations = variant['properties']['operations']
        assert operations['maxItems'] == 20
        assert operations['minItems'] == (0 if kind == 'create_scene' else 1)
        ops = {s['properties']['op']['enum'][0]: s for s in operations['items']['oneOf']}
        assert ops.keys() == SCENE_OPS
        assert set(ops['add_node']['required']) == set(add_node)

    invalid = dict(action, operations=[{'op': 'instantiate_scene'}])
    denied = call(client, 'assistant_plan', action=invalid)
    assert denied['kind'] == 'invalid_input', denied
    assert 'instantiate_scene' in denied['message'] and 'PackedScene' in denied['message']
    assert SCENE_OPS.issubset(denied['message'].replace(',', ' ').replace('.', ' ').split())
    mixed = call(client, 'assistant_plan', action={'action': 'plan', 'steps': [invalid]})
    assert mixed['kind'] == 'denied', mixed
    assert SCENE_OPS.issubset(mixed['hint'].replace(',', ' ').rstrip('.').split())
    assert physical(project) == before


def test_standalone_limits_visible_before_calls(mcp):
    client, project = mcp
    guide = client.rpc('initialize')['instructions']
    tools = {tool['name']: tool for tool in client.rpc('tools/list')['tools']}
    context = ok(client, 'context', sections=['project', 'editor', 'runtime'])
    assert context['sections']['project']['source'] == 'fs'
    assert {'editor': 'no_module', 'runtime': 'no_module'} == {
        row['name']: row['reason'] for row in context['unavailable']}
    (project / 'example.gd').write_bytes(b'extends Node\n')
    verify = ok(client, 'verify', path='res://example.gd', kinds=['headless'])
    assert not verify['checked'] and verify['unavailable'][0]['kind'] == 'headless'
    assert 'no_module' in guide and 'headless' in guide
    assert 'headless' in tools['verify']['description']
    assert 'provider/model' in tools['assistant_turn']['description']


def test_rollback_blocks_before_deleting_files_when_uid_appeared(mcp):
    client, project = mcp
    before = physical(project)
    plan = ok(client, 'assistant_plan', operations=[
        {'create_file': {'path': 'res://new/nested/example.gd', 'content': 'extends Node\n'}},
        {'create_file': {'path': 'res://note.txt', 'content': 'keep until rollback\n'}},
    ])
    assert physical(project) == before
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED'
    uid = project / 'new' / 'nested' / 'example.gd.uid'
    # Simulate the editor's post-apply import without opening the user's editor.
    uid.write_bytes(b'uid://example\n')
    committed = physical(project)
    args = dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    blocked = call(client, 'assistant_rollback', **args)
    assert blocked['kind'] == 'conflict', blocked
    assert physical(project) == committed
    assert blocked['details'] == {'path': 'res://new/nested', 'reason': 'directory_changed'}

    uid.unlink()
    assert ok(client, 'assistant_rollback', **args)['state'] == 'ROLLED_BACK'
    assert physical(project) == before and not (project / 'new').exists()
