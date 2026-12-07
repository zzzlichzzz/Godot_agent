"""Whole native PNG actions and truthful budgets; scripted, never provider acceptance."""
import json
import os
import time
from contextlib import contextmanager
from functools import partial

import pytest
from python.formats.png import encode
from tests.py.integration.test_graphics_stdio import Stdio
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


def wait_for(path):
    deadline = time.monotonic() + 30
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(.05)
    assert path.exists(), f'Native rendezvous missing: {path.name}'


@contextmanager
def prepared_budget_client(tmp_path, case):
    if case != 'budget':
        yield None
        return
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit installed EXE required; not acceptance when skipped')
    project = tmp_path/'project'
    project.mkdir(exist_ok=True)
    (project/'project.godot').write_text(
        'config_version=5\n[application]\nconfig/name="Modeling roundtrip"\n', encoding='utf-8')
    client = Stdio(project, tmp_path/'state/rebuild_state', tmp_path/'async-mcp.log', executable)
    try:
        # Cold onefile startup is not part of the native consent rendezvous.
        # Preserve the existing 30-second RPC and native handshake limits.
        client.rpc('initialize', clientInfo=dict(name='Scripted async budget regression', version='1'))
        yield client
    finally:
        client.close()


def exchange(project, state, *, client=None):
    wait_for(project/'native-ready.marker')
    png = encode(2, 2, bytes([255, 100, 30, 255])*4)
    (project/'fixture.png').write_bytes(png)
    if os.environ['GODOT_AGENT_ASYNC_CASE'] != 'budget':
        (project/'fixture-ready.marker').touch()
        return
    assert client is not None, 'Budget MCP must initialize before native startup'
    snapshots = []
    try:
        def resource():
            reply = client.rpc('resources/read', uri='godot-agent://modeling/connection')
            answer = json.loads(reply['contents'][0]['text'])
            snapshots.append(answer)
            return answer

        pending = resource()
        assert 'scope' not in pending and 'remaining_commands' not in pending
        (project/'mcp-connection.marker').write_text(pending['connection_id'], encoding='utf-8')
        (project/'fixture-ready.marker').touch()
        wait_for(project/'mcp-approved.marker')
        approved = resource()
        assert approved['consent'] == 'approved' and approved['remaining_commands'] == 8
        scope = approved['scope']

        def command(name, request_id, **extra):
            reply = client.rpc('tools/call', name='modeling_ai', arguments=dict(command=name,
                identity=scope['context']['identity'], draft_id=scope['draft_id'],
                request_id=request_id, **extra))
            return json.loads(reply['content'][0]['text'])

        created = command('draft_create', 'create', expected_revision=scope['context']['revision'])
        assert created['ok'], created
        assert resource()['remaining_commands'] == 7
        assert command('draft_create', 'create', expected_revision=scope['context']['revision']) == created
        assert resource()['remaining_commands'] == 7, 'Replay must not invent a new command'
        for index in range(6):
            diagnosed = command('draft_diagnostics', f'diagnostic{index}')
            assert diagnosed['ok'], diagnosed
            assert resource()['remaining_commands'] == 6-index
        # The eighth slot is reserved for completion, not another diagnostic.
        reserved = command('draft_diagnostics', 'reserved-completion-slot')
        assert not reserved['ok'] and reserved['kind'] == 'unavailable', reserved
        assert resource()['remaining_commands'] == 1, 'Refused non-final command spends no slot'
        rejected = command('draft_reject', 'finish')
        assert rejected['ok'] and rejected['result']['state'] == 'REJECTED', rejected
        completed = resource()
        assert completed['consent'] == 'revoked'
        assert 'scope' not in completed and 'remaining_commands' not in completed
        exhausted = command('draft_diagnostics', 'after-completion')
        assert not exhausted['ok'] and exhausted['kind'] == 'unavailable', exhausted
        (project/'mcp-budget-checked.marker').touch()
        wait_for(project/'mcp-revoked.marker')
        revoked = resource()
        assert revoked['consent'] == 'revoked'
        assert 'scope' not in revoked and 'remaining_commands' not in revoked
        (project/'mcp-done.marker').touch()
    finally:
        (project.parent/'mcp-budget-snapshots.json').write_text(json.dumps(snapshots, indent=2), encoding='utf-8')


@pytest.mark.needs_live
@pytest.mark.parametrize('case', ['whole_action', 'indexed_texture', 'budget'])
def test_whole_png_completion_and_available_native_mcp_budgets(tmp_path, monkeypatch, case):
    monkeypatch.setenv('GODOT_AGENT_ASYNC_CASE', case)
    with prepared_budget_client(tmp_path, case) as client:
        run_native_roundtrip(tmp_path, 'async_actions', 'MODELING_ASYNC_ACTIONS_OK',
                             interaction=partial(exchange, client=client), editor_plugin=True)
    output = (tmp_path/'godot.log').read_text('utf-8')
    assert 'ERROR:' not in output, output
    evidence = json.loads((tmp_path/'project/async-evidence.json').read_text('utf-8'))
    assert evidence['case'] == case and evidence['complete'] is True
    assert not (tmp_path/'project/models').exists(), 'Draft actions must not publish model files'
