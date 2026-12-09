"""Authorized MCP clients confirm each text diff without a second human dialogue."""
import json
import os
from pathlib import Path

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio
from tests.py.transfer_t1.test_write import physical


@pytest.mark.needs_live
@pytest.mark.parametrize('packaged', [False, True], ids=['source', 'installed-exe'])
def test_mcp_delegated_text_edits_keep_preview_confirmation_and_rollback(tmp_path, packaged):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    executable = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', '')) if packaged else None
    if not godot.is_file() or (packaged and not executable.is_file()):
        pytest.skip('real Godot and explicit installed EXE required; skip is not acceptance')
    project, state = tmp_path / 'project', tmp_path / 'external-state'
    project.mkdir()
    (project / 'project.godot').write_bytes(
        b'config_version=5\n[application]\nconfig/name="Delegated MCP text edits"\n')
    (project / 'unchanged.txt').write_bytes(b'\xef\xbb\xbfuntouched\r\n')
    before = physical(project)
    client = Stdio(project, state, tmp_path / 'mcp.log', executable)

    def call(tool, **arguments):
        reply = client.rpc('tools/call', name=tool, arguments=arguments)
        return json.loads(reply['content'][0]['text'])

    def ok(tool, **arguments):
        result = call(tool, **arguments)
        assert result['ok'], result
        return result['result']

    def preview(operation):
        snapshot = physical(project)
        plan = ok('assistant_plan', operations=[operation])
        assert physical(project) == snapshot
        assert [row['path'] for row in plan['diffs']] == ['res://scripts/player.gd']
        return plan

    def confirm(plan, approved=True):
        return ok('assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=approved)

    def assert_wal(plan):
        journals = list(state.rglob(plan['plan_id'] + '.jsonl'))
        assert len(journals) == 1
        rows = [json.loads(line) for line in journals[0].read_text('utf-8').splitlines()]
        states = [row['state'] for row in rows]
        assert states.index('PREPARED') < states.index('USER_CONFIRMED')
        assert states.index('USER_CONFIRMED') < states.index('APPLYING') < states.index('COMMITTED')

    content = 'extends Node\nvar speed := 2.0\n# Текст разрешённой задачи.\n'
    operation = {'patch_file': dict(path='res://scripts/player.gd',
                                   search='var speed := 2.0', replace='var speed := 3.0')}
    try:
        initialized = client.rpc('initialize', clientInfo=dict(name='Delegated edit regression', version='1'))
        assert 'without asking for approval of each diff' in initialized['instructions']
        tools = {tool['name']: tool for tool in client.rpc('tools/list')['tools']}
        for name in ('assistant_plan', 'assistant_confirm'):
            assert 'без повторного согласия на каждый diff' in tools[name]['description']
        assert physical(project) == before

        created = preview({'create_file': dict(path='res://scripts/player.gd', content=content)})
        args = dict(plan_id=created['plan_id'], digest=created['digest'])
        assert not call('write_apply', **args)['ok']
        assert not call('assistant_confirm', **args)['ok']
        assert not call('assistant_confirm', **dict(args, digest='0' * 64, approved=True))['ok']
        assert physical(project) == before
        created_receipt = confirm(created)
        assert created_receipt['state'] == 'COMMITTED'
        assert (project / 'scripts/player.gd').read_bytes() == content.encode('utf-8')
        assert_wal(created)
        assert not call('assistant_confirm', **args, approved=True)['ok']
        with_script = physical(project)

        stale = preview(operation)
        (project / 'scripts/player.gd').write_bytes(content.encode('utf-8') + b'# foreign edit\r\n')
        foreign = physical(project)
        refused = call('assistant_confirm', plan_id=stale['plan_id'], digest=stale['digest'], approved=True)
        assert not refused['ok'] and refused['kind'] == 'stale_plan', refused
        assert physical(project) == foreign
        (project / 'scripts/player.gd').write_bytes(content.encode('utf-8'))

        rejected = preview(operation)
        assert confirm(rejected, False)['state'] == 'REJECTED'
        assert not call('assistant_confirm', plan_id=rejected['plan_id'],
                        digest=rejected['digest'], approved=True)['ok']
        assert physical(project) == with_script

        patched = preview(operation)
        patched_receipt = confirm(patched)
        assert patched_receipt['state'] == 'COMMITTED'
        assert (project / 'scripts/player.gd').read_bytes() == content.replace(
            'var speed := 2.0', 'var speed := 3.0').encode('utf-8')
        assert_wal(patched)

        for plan, receipt, expected in ((patched, patched_receipt, with_script),
                                        (created, created_receipt, before)):
            undone = ok('assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
            assert undone['state'] == 'ROLLED_BACK' and physical(project) == expected
        assert not (project / 'scripts').exists()
    finally:
        client.close()
    assert client.process.returncode == 0, client.log.name
