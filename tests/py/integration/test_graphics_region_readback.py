"""Common dispatcher and real MCP: opt-in exact masks aid local correction."""
import copy
import json
import os
import pytest
from python.modules.graphics.editor.skill import call as skill
from python.runtime.bootstrap import build_agent, default_ports
from tests.py.integration.test_graphics_ai import drawing, call, preview
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_graphics_stdio import Stdio

RED = [220, 50, 50, 255]
ORANGE = [240, 150, 30, 255]
PLAN = dict(brief='Small two-role correction', light='none',
            roles={'a': [RED, RED, RED], 'b': [ORANGE, ORANGE, ORANGE]})
RUNS = {'a': [[1, 0, 1]], 'b': [[1, 2, 3]]}
MOVED = {'a': [[1, 0, 0]], 'b': [[1, 1, 3]]}


def flats(agent, identity):
    call(agent, identity, 'draft_create', 'create', plan=PLAN)
    call(agent, identity, 'draft_batch', 'shape', expected_revision=0,
         operations=[dict(op='rectangle', rect=[0, 1, 4, 1], color=RED, filled=True)])
    preview(agent, identity, 'shape-view')
    call(agent, identity, 'draft_advance', 'flats', expected_revision=1)
    return call(agent, identity, 'draft_batch', 'roles', expected_revision=2,
                operations=[dict(op='region', role=name, runs=runs) for name, runs in RUNS.items()])


def read(agent, identity, request='read-runs'):
    return call(agent, identity, 'draft_read', request, query=dict(include_region_runs=True))


def test_opt_in_runs_persist_resume_and_replay_but_never_count_as_preview(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        wf = copy.deepcopy(ports['graphics_drafts'].load('draft_test')['workflow'])
        first = read(agent, identity)
        assert first['region_runs'] == RUNS and first['region_runs_revision'] == first['revision'] == 3
        first['region_runs']['a'][0][1] = 99
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        assert read(resumed, identity)['region_runs'] == RUNS
        fresh = read(resumed, identity, 'read-after-restart')
        assert fresh['region_runs'] == RUNS
        assert ports['graphics_drafts'].load('draft_test')['workflow'] == wf
        denied = call(agent, identity, 'draft_advance', 'not-inspected', ok=False, expected_revision=3)
        assert denied['kind'] == 'denied'
        assert ports['graphics_store'].load(identity['document_id']) == working


def test_default_false_and_other_commands_never_implicitly_return_region_runs(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        batched = flats(agent, identity)
        for reply in (batched, call(agent, identity, 'draft_read', 'default'),
                      call(agent, identity, 'draft_read', 'off', query=dict(include_region_runs=False)),
                      call(agent, identity, 'draft_diagnostics', 'diagnostics')):
            assert 'region_runs' not in reply and 'region_runs_revision' not in reply
        assert read(agent, identity)['region_runs'] == RUNS
        assert 'region_runs' not in call(agent, identity, 'draft_read', 'default-next')
        denied = call(agent, identity, 'draft_diagnostics', 'not-opt-in-here', ok=False,
                      query=dict(include_region_runs=True))
        assert denied['kind'] == 'invalid_input'


def test_actual_read_modify_replace_transfers_one_pixel_and_retains_old_receipt_revision(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        before = read(agent, identity, 'before')
        current = copy.deepcopy(before['region_runs'])
        current['a'][0][2] -= 1
        current['b'][0][1] -= 1
        changed = call(agent, identity, 'draft_batch', 'transfer', expected_revision=before['revision'],
                       operations=[dict(op='region', role=name, runs=current[name]) for name in ('a', 'b')])
        assert changed['phase'] == 'flats' and changed['revision'] == 4
        assert changed['last_effect']['visual_changed_pixels'] == 1
        after = read(agent, identity, 'after')
        assert after['region_runs'] == MOVED and after['region_runs_revision'] == 4
        replayed = read(agent, identity, 'before')
        assert replayed['region_runs'] == RUNS and replayed['region_runs_revision'] == 3
        assert read(agent, identity, 'fresh')['region_runs_revision'] == 4


@pytest.mark.parametrize('old_query,new_query', [(None, True), (False, True), (True, None), (True, False)])
def test_read_request_id_cannot_change_its_opt_in_contract(tmp_path, old_query, new_query):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        old = {} if old_query is None else dict(query=dict(include_region_runs=old_query))
        new = {} if new_query is None else dict(query=dict(include_region_runs=new_query))
        receipt = call(agent, identity, 'draft_read', 'frozen-read-request', **old)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        denied = call(agent, identity, 'draft_read', 'frozen-read-request', ok=False, **new)
        assert denied['kind'] == 'conflict' and 'result' not in denied
        assert ports['graphics_drafts'].load('draft_test') == before
        assert ports['graphics_store'].load(identity['document_id']) == working
        assert call(agent, identity, 'draft_read', 'frozen-read-request', **old) == receipt
        assert ports['graphics_drafts'].load('draft_test') == before


@pytest.mark.parametrize('query', [{}, {'include_region_runs': 1}, {'include_region_runs': 'true'},
                                  {'include_region_runs': None}, {'include_region_runs': []},
                                  {'PRIVATE_UNKNOWN': 'PRIVATE_SECRET'},
                                  {'include_region_runs': True, 'roles': ['PRIVATE_SECRET']}])
def test_invalid_read_queries_are_safe_and_do_not_change_durable_state(tmp_path, query):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        denied = call(agent, identity, 'draft_read', 'invalid-read', query=query, ok=False)
        assert denied['kind'] == 'invalid_input' and denied['hint']
        assert denied['details']['reason'] == 'graphics_read_query'
        assert denied['details']['draft_unchanged'] is True
        assert 'PRIVATE_' not in json.dumps(denied)
        assert ports['graphics_drafts'].load('draft_test') == before
        assert ports['graphics_store'].load(identity['document_id']) == working


def test_guidance_names_optional_query_replacement_order_and_connected_points():
    found = skill(dict(command='discover'))
    assert found['command_fields']['draft_read']['optional_fields'] == ['query']
    assert found['command_fields']['draft_preview']['optional_fields'] == []
    content = skill(dict(command='load', section='tools'))['content']
    for phrase in ('include_region_runs', 'full-role replacement', 'donor first', 'connected path',
                   'runs:[]', 'default', 'fresh request_id', 'region_runs_revision'):
        assert phrase in content
    assert 'not a complete nested JSON schema' in content


def run_stdio_region_readback(tmp_path, executable=None):
    project = tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'cli', state_dir=str(tmp_path/'state'))
    agent = build_agent(str(project), 'cli', ports=ports)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='Role readback fixture', width=4, height=4)['identity']
    client = Stdio(project, tmp_path/'state', tmp_path/'mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Role-mask reader', version='1'))
        resource = client.resource()
        def rpc(command, request, ok=True, **arguments):
            response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                identity=identity, draft_id=base['draft_id'], request_id=request, **arguments))
            value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
            assert value['ok'] == ok, value
            return value['result'] if ok else value
        base = dict(draft_id='unapproved')
        denied = rpc('draft_read', 'not-approved', ok=False, query=dict(include_region_runs=True))
        assert denied['kind'] == 'unavailable' and client.resource()['consent'] == 'not_requested'
        prepared = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=0,
                          request_id='prepare', connection_id=resource['connection_id'])
        invoke(agent, ports, action='mcp_decision', identity=identity, connection_id=resource['connection_id'],
               ticket_id=prepared['scope']['ticket_id'], approved=True)
        base = dict(draft_id=client.resource()['scope']['draft_id'])
        rpc('draft_create', 'create', plan=PLAN)
        rpc('draft_batch', 'shape', expected_revision=0,
            operations=[dict(op='rectangle', rect=[0, 1, 4, 1], color=RED, filled=True)])
        rpc('draft_preview', 'view', query=dict(x=0, y=0, width=4, height=4))
        rpc('draft_advance', 'flats', expected_revision=1)
        rpc('draft_batch', 'roles', expected_revision=2,
            operations=[dict(op='region', role=name, runs=runs) for name, runs in RUNS.items()])
        assert 'region_runs' not in rpc('draft_read', 'normal')
        exact = rpc('draft_read', 'runs', query=dict(include_region_runs=True))
        assert exact['region_runs'] == RUNS and exact['region_runs_revision'] == 3
        denied = rpc('draft_advance', 'read-not-view', ok=False, expected_revision=3)
        assert denied['kind'] == 'denied'
        rpc('draft_batch', 'transfer', expected_revision=exact['revision'], operations=[
            dict(op='region', role=name, runs=runs) for name, runs in MOVED.items()])
        after = rpc('draft_read', 'after', query=dict(include_region_runs=True))
        assert after['region_runs'] == MOVED and after['region_runs_revision'] == 4
        assert rpc('draft_reject', 'reject')['status'] == 'rejected'
        assert not ports['graphics_store'].load(identity['document_id'])['dirty']
    finally:
        client.close()


def test_public_source_mcp_role_readback_and_one_pixel_replacement(tmp_path):
    run_stdio_region_readback(tmp_path)


@pytest.mark.needs_live
def test_public_packaged_mcp_role_readback_and_one_pixel_replacement(tmp_path):
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    run_stdio_region_readback(tmp_path, executable)
