"""Malformed MCP envelopes never dispatch; real tool calls retain the shared write funnel."""
from io import BytesIO, StringIO, TextIOWrapper
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from python.channels.mcp.stdio import serve_stdio
from tests.py.transfer_t1.test_write import client, physical


def wire(value):
    return (json.dumps(value) + '\n').encode()


def request(name, arguments=None, identifier=1):
    return dict(jsonrpc='2.0', id=identifier, method='tools/call',
                params=dict(name=name, arguments=arguments or {}))


class RecordingAgent:
    def __init__(self): self.calls = []
    def tools(self): return []
    def call(self, name, arguments):
        self.calls.append((name, arguments))
        return dict(ok=True, result={'text':'test'})


BAD = [
    dict(jsonrpc='1.0', id=1, method='tools/call', params={'name':'write_apply'}),
    dict(id=1, method='tools/call', params={'name':'write_apply'}),
    dict(jsonrpc='2.0', id=True, method='tools/call', params={'name':'write_apply'}),
    dict(jsonrpc='2.0', id=[], method='tools/call', params={'name':'write_apply'}),
    dict(jsonrpc='2.0', id={}, method='tools/call', params={'name':'write_apply'}),
    dict(jsonrpc='2.0', id=None, method='tools/call', params={'name':'write_apply'}),
    dict(jsonrpc='2.0', id=1.5, method='tools/call', params={'name':'write_apply'}),
    dict(jsonrpc='2.0', method='tools/call', params={'name':'write_apply'}),
] + [dict(jsonrpc='2.0', id=1, method='tools/call', params={'name':'write_apply', 'arguments':v})
     for v in [[], False, 0, '', ['bad'], None]]


@pytest.mark.parametrize('body', BAD)
def test_invalid_envelopes_never_dispatch_and_next_request_survives(body):
    agent = RecordingAgent()
    output = StringIO()
    serve_stdio(agent, BytesIO(wire(body) + wire(dict(jsonrpc='2.0', id=99, method='tools/list'))), output)
    replies = [json.loads(line) for line in output.getvalue().splitlines()]
    assert not agent.calls
    assert replies[-1]['id'] == 99 and replies[-1]['result']['tools'] == []
    assert all('error' in reply for reply in replies[:-1])


def test_ping_uses_empty_result_before_and_after_initialization_without_tools():
    agent = RecordingAgent()
    output = StringIO()
    frames = [dict(jsonrpc='2.0', id=1, method='ping'),
              dict(jsonrpc='2.0', id=2, method='initialize', params=dict(
                  protocolVersion='2024-11-05', capabilities={}, clientInfo=dict(name='probe', version='1'))),
              dict(jsonrpc='2.0', method='notifications/initialized'),
              dict(jsonrpc='2.0', id=3, method='ping'),
              dict(jsonrpc='2.0', id=4, method='tools/list')]
    serve_stdio(agent, BytesIO(b''.join(map(wire, frames))), output)
    replies = [json.loads(line) for line in output.getvalue().splitlines()]
    assert [reply['id'] for reply in replies] == [1, 2, 3, 4]
    assert replies[0] == dict(jsonrpc='2.0', id=1, result={})
    assert replies[2] == dict(jsonrpc='2.0', id=3, result={})
    assert replies[1]['result']['protocolVersion'] == '2024-11-05'
    assert replies[3]['result']['tools'] == [] and not agent.calls


def test_integer_valued_numeric_id_is_preserved_without_narrowing_protocol_schema():
    output = StringIO()
    agent = RecordingAgent()
    serve_stdio(agent, BytesIO(wire(dict(jsonrpc='2.0', id=1.0, method='tools/list'))), output)
    assert json.loads(output.getvalue()) == dict(jsonrpc='2.0', id=1.0, result={'tools':[]})
    assert not agent.calls


@pytest.mark.parametrize('raw', [
    b'{"jsonrpc":"2.0","id":1,"method":"tools/list","method":"tools/call","params":{"name":"write_apply"}}\n',
    b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"read","name":"write_apply"}}\n',
])
def test_duplicate_request_keys_never_choose_the_last_operation(raw):
    agent = RecordingAgent()
    output = StringIO()
    serve_stdio(agent, BytesIO(raw + wire(dict(jsonrpc='2.0', id=99, method='tools/list'))), output)
    replies = [json.loads(line) for line in output.getvalue().splitlines()]
    assert not agent.calls and replies[0]['error']['code'] == -32700
    assert replies[-1]['id'] == 99 and 'result' in replies[-1]


def test_unicode_tool_data_cannot_break_utf8_transport():
    class UnicodeAgent(RecordingAgent):
        def call(self, name, arguments): return dict(ok=True, result={'text':'bad surrogate: \ud800'})
    binary = BytesIO()
    output = TextIOWrapper(binary, encoding='utf-8', errors='strict')
    serve_stdio(UnicodeAgent(), BytesIO(wire(request('read')) + wire(dict(jsonrpc='2.0', id=99, method='tools/list'))), output)
    output.flush()
    replies = [json.loads(line) for line in binary.getvalue().splitlines()]
    assert json.loads(replies[0]['result']['content'][0]['text'])['result']['text'] == 'bad surrogate: \ud800'
    assert replies[-1]['id'] == 99


def call(agent, name, arguments):
    output = StringIO()
    serve_stdio(agent, BytesIO(wire(request(name, arguments))), output)
    reply = json.loads(output.getvalue())
    assert 'result' in reply, reply
    return json.loads(reply['result']['content'][0]['text'])


@pytest.mark.parametrize('content', ['\ud800', 'prefix \udfff suffix'])
def test_stdio_invalid_file_unicode_is_a_typed_refusal_without_effects(client, content):
    agent, project, _ = client
    before = physical(project)
    result = call(agent, 'assistant_plan', {'action':dict(action='create_file',
                  path='res://unicode.txt', content=content)})
    assert not result['ok'] and result['kind'] == 'invalid_input', result
    assert physical(project) == before
    output = StringIO()
    serve_stdio(agent, BytesIO(wire(dict(jsonrpc='2.0', id=2, method='ping'))), output)
    assert json.loads(output.getvalue()) == dict(jsonrpc='2.0', id=2, result={})


@pytest.mark.parametrize('budget', [1, 2, 3])
def test_incomplete_model_turn_ends_safely_and_stdio_remains_usable(client, budget):
    from tests.py.transfer_t1.test_turn import packet, with_packets
    agent, gateway, project = with_packets(client, [packet(text='Partial.', done=False)] * budget
                                           + [packet(text='Continued safely.')])
    before = physical(project)
    result = call(agent, 'assistant_turn', dict(text='Answer.', max_turns=budget))
    assert result['ok'] and result['result']['state'] == 'final', result
    assert result['result']['action'] is None and result['result']['plan'] is None
    assert result['result']['turns_used'] == budget and len(gateway.sent) == budget
    assert physical(project) == before
    continued = call(agent, 'assistant_turn', dict(text='Continue.', max_turns=1))
    assert continued['ok'] and continued['result']['text'] == 'Continued safely.', continued
    assert physical(project) == before


def test_stdio_preserves_preview_approval_digest_replay_and_rollback(client):
    agent, project, state = client
    before = physical(project)
    proposal = {'action':'create_file', 'path':'res://mcp.txt', 'content':'approved MCP text\n'}
    plan = call(agent, 'assistant_plan', {'action':proposal})
    assert plan['ok'], plan
    plan = plan['result']
    assert physical(project) == before
    args = dict(plan_id=plan['plan_id'], digest=plan['digest'])
    for name, invalid in [('write_apply', args), ('assistant_confirm', args),
                          ('assistant_confirm', dict(args, approved='yes')),
                          ('assistant_confirm', dict(args, approved=True, digest='0'*64))]:
        assert not call(agent, name, invalid)['ok']
        assert physical(project) == before
    receipt = call(agent, 'assistant_confirm', dict(args, approved=True))
    assert receipt['ok'] and receipt['result']['state'] == 'COMMITTED', receipt
    assert physical(project) == dict(before, **{'mcp.txt':b'approved MCP text\n'})
    assert not call(agent, 'assistant_confirm', dict(args, approved=True))['ok']
    result = call(agent, 'assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=receipt['result']['entry_id']))
    assert result['ok'] and result['result']['state'] == 'ROLLED_BACK'
    assert physical(project) == before and list(state.rglob(plan['plan_id']+'.jsonl'))


def test_stdio_missing_read_returns_non_retry_discovery_hint(client):
    agent, _, _ = client

    result = call(agent, 'read', {'path': 'res://missing.gd', 'max_chars': 170000})

    assert not result['ok'] and result['kind'] == 'not_found', result
    assert 'Не повторяйте этот путь' in result['hint']
    assert 'tree' in result['hint'] and 'search' in result['hint']
    assert result['details'] == {
        'path': 'res://missing.gd', 'retryable': False,
        'discover_with': ['tree', 'search']}


def test_stdio_read_response_path_matches_each_request(client):
    agent, _, _ = client
    output = StringIO()
    frames = [request('read', {'path': 'res://hero.gd'}, identifier=11),
              request('read', {'path': 'res://missing.gd'}, identifier=12),
              request('read', {'path': 'res://level.tscn'}, identifier=13)]
    serve_stdio(agent, BytesIO(b''.join(map(wire, frames))), output)
    replies = [json.loads(line) for line in output.getvalue().splitlines()]
    assert [reply['id'] for reply in replies] == [11, 12, 13]
    payloads = [json.loads(reply['result']['content'][0]['text']) for reply in replies]
    assert payloads[0]['result']['path'] == 'res://hero.gd'
    assert payloads[1]['details']['path'] == 'res://missing.gd'
    assert payloads[1]['details']['retryable'] is False
    assert payloads[2]['result']['path'] == 'res://level.tscn'


def test_stdio_claimed_auto_consent_cannot_replace_exact_confirmation(client):
    agent, project, _ = client
    before = physical(project)
    proposal = dict(action='create_file', path='res://delegated.txt', content='authorized scope only\n')
    for flag in ('auto_apply', 'auto_approve', 'consent'):
        result = call(agent, 'assistant_plan', dict(action=proposal, **{flag:True}))
        assert not result['ok'] and result['kind'] == 'invalid_input', result
        assert physical(project) == before
    plan = call(agent, 'assistant_plan', {'action':proposal})
    assert plan['ok'], plan
    args = dict(plan_id=plan['result']['plan_id'], digest=plan['result']['digest'])
    for tool in ('assistant_confirm', 'write_apply'):
        envelope = request(tool, args)
        envelope['params']['_meta'] = {'ai.opencode/sessionID':'ses_foreign',
                                      'approved':True, 'auto_apply':True}
        output = StringIO()
        serve_stdio(agent, BytesIO(wire(envelope)), output)
        reply = json.loads(output.getvalue())
        result = json.loads(reply['result']['content'][0]['text'])
        assert not result['ok'], result
        assert physical(project) == before


def test_stdio_stale_project_and_protected_paths_are_refused(client, tmp_path):
    agent, project, state = client
    outside = tmp_path/'outside.txt'
    outside.write_bytes(b'not owned')
    before = physical(project)
    for path in ['../outside.txt', str(outside), 'res://addons/unsafe.txt', 'res://.godot/unsafe.txt']:
        result = call(agent, 'assistant_plan', {'action':{'action':'create_file', 'path':path, 'content':'bad'}})
        assert not result['ok'], result
        assert physical(project) == before and outside.read_bytes() == b'not owned'
    plan = call(agent, 'assistant_plan', {'action':{'action':'create_file', 'path':'res://stale.txt', 'content':'owned preview\n'}})
    assert plan['ok'], plan
    plan = plan['result']
    (project/'stale.txt').write_bytes(b'foreign change\n')
    changed = physical(project)
    assert not call(agent, 'assistant_confirm', dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True))['ok']
    assert physical(project) == changed


def test_stdio_symlink_cannot_grant_outside_project_access(client, tmp_path):
    agent, project, _ = client
    outside = tmp_path/'private'
    outside.mkdir()
    marker = outside/'secret.txt'
    marker.write_bytes(b'outside project')
    try:
        os.symlink(outside, project/'escape', target_is_directory=True)
    except OSError as error:
        if getattr(error, 'winerror', None) == 1314:
            pytest.skip('symlink unsupported: WinError 1314; exercised on native Linux')
        raise
    before = physical(project)
    read = call(agent, 'read', {'path':'res://escape/secret.txt'})
    write = call(agent, 'assistant_plan', {'action':{'action':'create_file',
                 'path':'res://escape/new.txt', 'content':'not authorized'}})
    assert not read['ok'] and not write['ok'], (read, write)
    assert physical(project) == before and marker.read_bytes() == b'outside project'
    assert not (outside/'new.txt').exists()


def test_actual_stdio_entry_starts_lists_and_previews_without_writing(client):
    _, project, state = client
    before = physical(project)
    frames = [dict(jsonrpc='2.0', id=1, method='initialize'),
              dict(jsonrpc='2.0', method='notifications/initialized'),
              dict(jsonrpc='2.0', id=2, method='tools/list'),
              request('assistant_plan', {'action':{'action':'create_file', 'path':'res://mcp-process.txt', 'content':'preview only'}}, 3)]
    result = subprocess.run([sys.executable, '-B', '-m', 'python.channels.mcp.stdio', '--project', str(project),
                             '--state', str(state)], input=b''.join(map(wire, frames)), capture_output=True,
                            cwd=Path(__file__).resolve().parents[3], env=dict(os.environ, PYTHONIOENCODING='utf-8'), timeout=120)
    assert result.returncode == 0, result.stderr.decode('utf-8', 'replace')
    replies = [json.loads(line) for line in result.stdout.splitlines()]
    assert [reply['id'] for reply in replies] == [1, 2, 3], replies
    assert 'assistant_plan' in {tool['name'] for tool in replies[1]['result']['tools']}
    preview = json.loads(replies[2]['result']['content'][0]['text'])
    assert preview['ok'] and preview['result']['diffs'][0]['after'] == 'preview only'
    assert physical(project) == before
