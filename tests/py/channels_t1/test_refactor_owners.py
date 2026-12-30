"""A panel description and confirmation must refer to the same read-only preparation."""
import base64
import json

import pytest

from python.channels.http.app import create_app
from python.runtime.bootstrap import build_agent
from tests.py.channels_t1.test_channels import http_client
from tests.py.transfer_t1.test_write import client, ok, physical


FILE = dict(action='rename_file', old_path='res://hero.gd', new_path='res://player.gd')
NODE = dict(action='rename_node', scene='res://level.tscn', node='%Hero', new_name='Player')
FILE_ROUTE = '/project/refactor/file/preview'
NODE_ROUTE = '/scene/refactor/node/preview'


@pytest.mark.parametrize('owner,route,action', [
    ('editing.file_refactor', FILE_ROUTE, FILE),
    ('scene_model.node_rename', NODE_ROUTE, NODE),
    ('scene_model.node_reparent', '/scene/refactor/node/reparent/preview',
     dict(action='reparent_node', scene=NODE['scene'], node=NODE['node'], new_parent='Missing')),
    ('scene_model.node_delete', '/scene/refactor/node/delete/preview',
     dict(action='delete_node', scene=NODE['scene'], node=NODE['node'])),
])
def test_disabled_owner_never_plans_through_an_alternate_path(http_client, owner, route, action):
    _, _, project, state, headers = http_client
    agent = build_agent(project, profile='cli', state_dir=state, settings={'disabled_modules': [owner]})
    http = create_app(project, state, agent=agent, native_routes=False).test_client()
    before = physical(project)
    plans = set(state.rglob('*.jsonl'))
    refused = agent.call('assistant_plan', dict(action=action))
    assert refused.get('kind') == 'unavailable', refused
    frame = '```agent_action\n' + json.dumps(action) + '\n```\n===DONE==='
    assert not ok(agent, 'judge', dict(full_text=frame))['acceptable']
    response = http.post(route, json=action, headers=headers)
    assert response.json.get('kind') == 'unavailable', response.json
    assert http.application.extensions['godot_session'].pending is None
    assert physical(project) == before and set(state.rglob('*.jsonl')) == plans
    assert agent.call('tree', {})['ok']


def test_file_preview_uses_one_snapshot_and_keeps_uid_and_import(http_client, monkeypatch):
    from python.substrate.assistant.native_bindings import NativeBindings
    NativeBindings().register()
    from python.substrate.editing import file_refactor
    http, _, project, _, headers = http_client
    (project / 'hero.gd.import').write_bytes(b'[deps]\nsource_file="res://hero.gd"\n')
    before = physical(project)
    calls = []
    prepare = file_refactor.prepare_file_rename

    def observed(*args, **kwargs):
        calls.append(args[1:3])
        return prepare(*args, **kwargs)

    monkeypatch.setattr(file_refactor, 'prepare_file_rename', observed)
    response = http.post(FILE_ROUTE, json=FILE, headers=headers)
    assert response.status_code == 200, response.json
    assert calls == [(FILE['old_path'], FILE['new_path'])]
    description, preview = response.json['prepared'], response.json['preview']
    assert description['file_count'] == len(description['diffs'])
    assert 'res://player.gd.import' in description['affected_paths']
    assert 'prepared' not in preview and physical(project) == before
    after = {row['path']: row['after'] for row in preview['diffs']}
    assert after['res://player.gd.uid'].encode() == before['hero.gd.uid']
    assert 'res://player.gd' in after['res://player.gd.import']


def test_panel_node_plan_uses_public_preview_exactly_once(http_client, monkeypatch):
    from python.modules.scene_model.node_rename.domain import core
    http, agent, project, _, headers = http_client
    before = physical(project)
    expected = ok(agent, 'node_rename_preview', dict(path=NODE['scene'], node=NODE['node'], new_name='Player'))
    calls = []
    prepare = core.prepare_rename

    def observed(*args, **kwargs):
        calls.append(args[1])
        return prepare(*args, **kwargs)

    monkeypatch.setattr(core, 'prepare_rename', observed)
    response = http.post(NODE_ROUTE, json=NODE, headers=headers)
    assert response.status_code == 200, response.json
    assert calls == [NODE['scene']]
    assert response.json['prepared']['diffs'] == [item['diff'] for item in expected['files']]
    assert response.json['preview']['diffs'] == [
        dict(path=row['path'], before=base64.b64decode(row['before_bytes']).decode(),
             after=base64.b64decode(row['after_bytes']).decode()) for row in expected['files']]
    assert physical(project) == before
