"""Actual common dispatcher and durable drafts, independent of model provider."""
import copy
import json
import pytest
from python.runtime.bootstrap import build_agent, default_ports
from tests.py.integration.test_graphics_ai import drawing, call, preview, PLAN
from tests.py.integration.test_graphics_publication import invoke
from python.modules.graphics.editor.domain.raster import composite
from tests.py.integration.test_graphics_stdio import Stdio

EDIT = dict(editable_runs=[[1, 1, 2]], feedback='Keep all pixels except this local feature unchanged.')


def test_constraint_is_enforced_atomically_and_survives_dispatcher_restart(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        created = call(agent, identity, 'draft_create', 'create', plan=dict(PLAN, edit=EDIT))
        assert created['edit']['feedback'] == EDIT['feedback']
        assert created['edit']['protected_pixels'] == 14
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        refused = call(agent, identity, 'draft_batch', 'refused', expected_revision=0, ok=False,
                       operations=[dict(op='paint', points=[[1, 1], [2, 2]], size=1, color=[0, 0, 0, 255])])
        assert refused['kind'] == 'denied'
        assert ports['graphics_drafts'].load('draft_test') == before
        call(agent, identity, 'draft_batch', 'local', expected_revision=0,
             operations=[dict(op='paint', points=[[1, 1]], size=1, color=[0, 0, 0, 255])])
        context = invoke(agent, ports, action='ai_context', identity=identity)
    fresh_ports = default_ports(str(tmp_path/'project'), 'test', state_dir=str(tmp_path/'state'))
    restarted = build_agent(str(tmp_path/'project'), 'test', ports=fresh_ports)
    scope = dict(ticket_id='ticket_test', draft_id='draft_test', context=context,
                 transport='panel', recipient=dict(kind='browser', name='local-test'))
    with fresh_ports['graphics_ai_authority'].approve(scope), fresh_ports['graphics_ai_authority'].grant('manual'):
        restored = call(restarted, identity, 'draft_read', 'resume')
        assert restored['edit'] == dict(created['edit'], changed_pixels=1, changed_bounds=[1, 1, 2, 2],
            changed_sample=[dict(at=[1, 1], before=[0, 0, 0, 0], after=[0, 0, 0, 255])])
        assert restored['revision'] == 1
        assert call(restarted, identity, 'draft_create', 'relax', plan=PLAN, ok=False)['kind'] == 'conflict'


def test_full_constraint_workflow_applies_exact_pixels_with_one_undo(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        original = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        call(agent, identity, 'draft_create', 'create', plan=dict(PLAN, edit=EDIT))
        call(agent, identity, 'draft_batch', 'shape', expected_revision=0,
             operations=[dict(op='paint', points=[[1, 1]], size=1, color=[0, 0, 0, 255])])
        preview(agent, identity, 'view-shape')
        call(agent, identity, 'draft_advance', 'flats', expected_revision=1)
        call(agent, identity, 'draft_batch', 'flat', expected_revision=2,
             operations=[dict(op='region', role='body', runs=[[1, 1, 1]])])
        for stage, revision in [('shading', 3), ('details', 4), ('ready', 5)]:
            preview(agent, identity, 'view-'+stage)
            call(agent, identity, 'draft_advance', 'to-'+stage, expected_revision=revision)
        preview(agent, identity, 'view-ready-final')
        receipt = call(agent, identity, 'draft_offer', 'apply', expected_revision=6)
        assert receipt['applied'] and receipt['edit']['protected_pixels_unchanged']
        current = ports['graphics_store'].load(identity['document_id'])
        raw = composite(current['session']['document'])
        assert raw[:20] == bytes(20) and raw[20:24] == bytes(PLAN['roles']['body'][1]) and raw[24:] == bytes(40)
        assert len(current['session']['undo']) == 1
        assert call(agent, identity, 'draft_offer', 'apply', expected_revision=6) == receipt
    invoke(agent, ports, action='undo', identity=identity, expected_revision=1, request_id='undo')
    undone = ports['graphics_store'].load(identity['document_id'])['session']['document']
    assert undone['layers'] == original['session']['document']['layers']
    assert sorted(p.name for p in (tmp_path/'project').iterdir()) == ['project.godot']


def test_real_mcp_stdio_returns_persisted_contract_and_refuses_escaping_brush(tmp_path):
    run_stdio_constraint(tmp_path)


@pytest.mark.parametrize('command', ['draft_back', 'draft_offer'])
def test_restore_and_offer_recheck_protected_pixels_before_committing(tmp_path, command):
    """Deliberate private-fixture corruption must not be trusted at either boundary."""
    from python.modules.graphics.editor.domain.document import decode_pixels, packed
    with drawing(tmp_path) as (agent, ports, identity):
        call(agent, identity, 'draft_create', 'create', plan=dict(PLAN, edit=EDIT))
        call(agent, identity, 'draft_batch', 'shape', expected_revision=0,
             operations=[dict(op='paint', points=[[1, 1]], size=1, color=[0, 0, 0, 255])])
        preview(agent, identity, 'shape-preview')
        call(agent, identity, 'draft_advance', 'to-flats', expected_revision=1)
        if command == 'draft_offer':
            call(agent, identity, 'draft_batch', 'flat', expected_revision=2,
                 operations=[dict(op='region', role='body', runs=[[1, 1, 1]])])
            for stage, revision in [('shading', 3), ('details', 4), ('ready', 5)]:
                preview(agent, identity, stage+'-preview')
                call(agent, identity, 'draft_advance', 'to-'+stage, expected_revision=revision)
            preview(agent, identity, 'ready-preview')
        drafts = ports['graphics_drafts']
        original = drafts.load('draft_test')
        corrupted = copy.deepcopy(original)
        workflow = corrupted['stages'][-1] if command == 'draft_back' else corrupted['workflow']
        details = next(row for row in workflow['document']['layers'] if row['id'] == workflow['layers']['details'])
        pixels = bytearray(decode_pixels(details['pixels'], 4, 4))
        pixels[:4] = bytes([180, 20, 40, 255])
        details['pixels'] = packed(pixels)
        drafts.save('draft_test', ports['graphics_store'].digest(original), corrupted)
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        refused = call(agent, identity, command, 'refuse-protected-state', ok=False,
                       expected_revision=corrupted['workflow']['document']['revision'])
        assert refused['kind'] == 'denied'
        assert drafts.load('draft_test') == corrupted
        assert ports['graphics_store'].load(identity['document_id']) == working


def run_stdio_constraint(tmp_path, executable=None):
    project = tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'cli', state_dir=str(tmp_path/'state'))
    agent = build_agent(str(project), 'cli', ports=ports)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='A different model client', width=4, height=4)['identity']
    client = Stdio(project, tmp_path/'state', tmp_path/'mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Provider-independent edit client', version='1'))
        resource = client.resource()
        grant = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=0,
                       request_id='prepare', connection_id=resource['connection_id'])
        invoke(agent, ports, action='mcp_decision', identity=identity, connection_id=resource['connection_id'],
               ticket_id=grant['scope']['ticket_id'], approved=True)
        scope = client.resource()['scope']
        base = dict(identity=identity, draft_id=scope['draft_id'])
        def rpc(command, request, **kwargs):
            response = client.rpc('tools/call', name='graphics_ai',
                                  arguments=dict(base, command=command, request_id=request, **kwargs))
            text = next(part['text'] for part in response['content'] if part['type'] == 'text')
            return response, json.loads(text)
        response, created = rpc('draft_create', 'create', plan=dict(PLAN, edit=EDIT))
        assert not response.get('isError') and created['result']['edit']['feedback'] == EDIT['feedback']
        response, denied = rpc('draft_batch', 'outside', expected_revision=0,
                               operations=[dict(op='paint', points=[[0, 0]], size=1, color=[0, 0, 0, 255])])
        assert response['isError'] and denied['kind'] == 'denied'
        assert denied['hint'] and denied['details']['protected_change_sample'] == [[0, 0]]
        assert denied['details']['protected_change_bounds'] == [0, 0, 1, 1]
        assert denied['details']['current_revision'] == 0 and denied['details']['draft_unchanged']
        response, restored = rpc('draft_read', 'resume')
        assert not response.get('isError') and restored['result']['revision'] == 0
        assert restored['result']['edit'] == created['result']['edit']
        response, stale = rpc('draft_batch', 'stale', expected_revision=99,
                              operations=[dict(op='clear', rect=[1, 1, 1, 1])])
        assert response['isError'] and stale['kind'] == 'stale_plan' and stale['hint']
        assert stale['details'] == dict(current_revision=0, expected_revision=99, draft_unchanged=True)
        response, painted = rpc('draft_batch', 'paint-inside', expected_revision=0,
                                operations=[dict(op='paint', points=[[1, 1]], size=1, color=[0, 0, 0, 255])])
        assert not response.get('isError')
        assert painted['result']['edit']['changed_sample'] == [dict(
            at=[1, 1], before=[0, 0, 0, 0], after=[0, 0, 0, 255])]
        assert painted['result']['last_effect']['visual_changed_pixels'] == 1
        response, cleared = rpc('draft_batch', 'clear-inside', expected_revision=1,
                                operations=[dict(op='clear', rect=[1, 1, 1, 1])])
        assert not response.get('isError') and cleared['result']['last_effect']['cleared_draft_pixels'] == 1
        response, empty = rpc('draft_batch', 'clear-empty', expected_revision=2,
                              operations=[dict(op='clear', rect=[1, 1, 1, 1])])
        assert not response.get('isError')
        assert empty['result']['last_effect']['warnings'] == ['clear_has_no_visible_effect']
        assert empty['result']['last_effect']['source_erasure_supported'] is False
        response, rejected = rpc('draft_reject', 'reject-finished-probe')
        assert not response.get('isError') and rejected['result']['status'] == 'rejected'
        assert client.resource()['consent'] == 'approved'
        response, terminal = rpc('draft_read', 'read-terminal')
        assert response['isError'] and terminal['kind'] == 'conflict'
        assert not ports['graphics_store'].load(identity['document_id'])['dirty']
    finally:
        client.close()


@pytest.mark.needs_live
def test_packaged_mcp_stdio_edit_contract(tmp_path):
    import os
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit packaged EXE required; a skip is not acceptance')
    run_stdio_constraint(tmp_path, executable)


@pytest.mark.needs_live
def test_packaged_mcp_native_edit_contract_and_undo_redo(tmp_path):
    """Exact installed/candidate EXE at both HTTP and MCP boundaries; no real project."""
    import os
    from tests.py.integration.test_graphics_turn import actions
    from tests.py.live.test_graphics_ai_native import wait_json
    from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip
    def interact(project, state):
        client = Stdio(project, state/'rebuild_state', tmp_path/'mcp.log',
                       executable=os.environ['GODOT_AGENT_TEST_SERVER_EXE'])
        try:
            client.rpc('initialize', clientInfo=dict(name='Native edit-constraint acceptance', version='1'))
            resource = client.resource()
            (project/'mcp_client.json').write_text(json.dumps(dict(connection_id=resource['connection_id'])), encoding='utf-8')
            selected = wait_json(project/'native-approved.json')
            scope = client.resource()['scope']
            for command in actions(selected['identity']):
                args = copy.deepcopy(command)
                tool = args.pop('action')
                if tool == 'graphics_ai':
                    args['draft_id'] = scope['draft_id']
                    if 'expected_revision' in args: args['expected_revision'] += scope['context']['revision']
                    if args['command'] == 'draft_create':
                        args['plan']['edit'] = dict(EDIT, editable_runs=[[1, 1, 2], [2, 1, 2]])
                response = client.rpc('tools/call', name=tool, arguments=args)
                assert not response.get('isError'), response
                if args.get('command') == 'draft_create':
                    denied = client.rpc('tools/call', name='graphics_ai', arguments=dict(
                        command='draft_batch', identity=selected['identity'], draft_id=scope['draft_id'],
                        request_id='protected-native-pixel', expected_revision=scope['context']['revision'],
                        operations=[dict(op='paint', points=[[0, 0]], size=1, color=[0, 0, 0, 255])]))
                    assert denied['isError']
                    text = next(part['text'] for part in denied['content'] if part['type'] == 'text')
                    error = json.loads(text)
                    assert error['kind'] == 'denied' and error['hint']
                    assert error['details']['protected_change_sample'] == [[0, 0]]
                    assert error['details']['draft_unchanged']
                if args.get('command') == 'draft_offer':
                    text = next(part['text'] for part in response['content'] if part['type'] == 'text')
                    receipt = json.loads(text)['result']
                    assert receipt['edit']['protected_pixels_unchanged'] and receipt['edit']['changed_pixels'] == 4
                    assert [item['at'] for item in receipt['edit']['changed_sample']] == [[1, 1], [2, 1], [1, 2], [2, 2]]
            assert client.resource()['consent'] == 'applied'
            (project/'mcp_done.json').write_text('{}', encoding='utf-8')
            evidence = wait_json(project/'native-verified.json')
            assert evidence['one_undo'] and evidence['manual_preserved'] and evidence['native_consent']
        finally:
            client.close()
    run_native_roundtrip(tmp_path, 'ai_roundtrip', 'GRAPHICS_AI_NATIVE_STDIO_OK',
                         scenario_directory='graphics', editor_plugin=True, interaction=interact)
