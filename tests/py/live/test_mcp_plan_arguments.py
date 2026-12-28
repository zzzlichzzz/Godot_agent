"""Recover from a malformed assistant_plan call over the same MCP connection."""
import json
from configparser import ConfigParser
from pathlib import Path

import pytest

from .test_mcp_feedback import call, mcp, ok
from .test_scene_plan_plugins import physical


pytestmark = pytest.mark.needs_live


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed'])
def test_correct_plan_arguments_after_rejection_over_stdio(mcp, tmp_path):
    client, project = mcp
    (project / 'notes.txt').write_bytes(b'PRIVATE_MARKER\r\nPRIVATE_MARKER\r\n')
    before = physical(project)
    initialized = client.rpc('initialize')
    manifest = ConfigParser(interpolation=None)
    manifest.read(Path(__file__).resolve().parents[3] / 'plugin.cfg', encoding='utf-8')
    expected_version = manifest.get('plugin', 'version').strip().strip('"\'')
    assert initialized['serverInfo']['version'] == expected_version
    guide = initialized['instructions']
    plan = next(tool for tool in client.rpc('tools/list')['tools'] if tool['name'] == 'assistant_plan')
    file = dict(action='create_file', path='res://new.txt', content='PRIVATE_CONTENT')
    settings = dict(action='edit_project_settings', operations=[dict(op='add_input_action', name='jump')])
    bad = [
        ({}, 'ровно одно'),
        (dict(action='create_file'), 'action.action'),
        (dict(action=dict(path='res://new.txt')), 'action.action'),
        (dict(operations=[file]), 'operations[0]'),
        (dict(operations=[{}]), 'operations[0]'),
        (dict(action=file, operations=[dict(create_file=dict(path='res://new.txt', content='x'))]), 'ровно одно'),
        (dict(action=dict(action='transaction', operations=[dict(create_file={})])), 'transaction'),
        (dict(action=dict(action='transaction', operations=[dict(file, type='text')])), 'transaction'),
        (dict(action=dict(action='transaction', operations=[settings])), 'plan.steps'),
        (dict(action=dict(action='plan', operations=[file])), 'plan.steps'),
        (dict(action=dict(action='plan', steps=[dict(create_file={})])), 'plan.steps'),
    ]
    for args, expected in bad:
        error = call(client, 'assistant_plan', **args)
        assert not error['ok'] and error['kind'] == 'invalid_input', error
        assert expected in error['hint'], error
        assert 'PRIVATE_CONTENT' not in json.dumps(error)
        assert physical(project) == before and not list((tmp_path / 'state').rglob('plan_*.jsonl'))

    ambiguous = call(client, 'assistant_plan', action=dict(
        action='patch_file', path='res://notes.txt', search='PRIVATE_MARKER', replace='x'))
    assert not ambiguous['ok'] and ambiguous['kind'] == 'invalid_input'
    assert ambiguous['details'] == {'match_count': 2, 'path': 'res://notes.txt'}
    assert 'PRIVATE_MARKER' not in json.dumps(ambiguous) and 'несколько' in ambiguous['hint'].lower()
    assert not list((tmp_path / 'state').rglob('plan_*.jsonl')) and physical(project) == before

    examples = plan['inputSchema']['examples']
    assert {args['action']['action'] if 'action' in args else 'operations' for args in examples} == {
        'create_file', 'operations', 'transaction', 'plan'}
    for args in examples:
        preview = ok(client, 'assistant_plan', **args)
        assert preview['state'] == 'PREPARED' and preview['plan_id'] and preview['digest'] and preview['diffs']
        if args.get('action', {}).get('action') == 'plan':
            assert preview['batch']['index'] == 1 and preview['batch']['total'] == 2
        assert physical(project) == before
        rejected = ok(client, 'assistant_confirm', plan_id=preview['plan_id'], digest=preview['digest'], approved=False)
        assert rejected['state'] == 'REJECTED' and physical(project) == before
    assert '{"action":{"action":"edit_project_settings","operations"' in guide
