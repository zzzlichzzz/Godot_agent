"""Public correction primitive retains the ordinary draft/revision/preview gates."""
import copy
import json
import os
import pytest
from tests.py.integration.test_graphics_ai import drawing, call, preview
from tests.py.integration.test_graphics_region_readback import flats, read, RUNS, MOVED, PLAN, RED
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_graphics_stdio import Stdio
from python.runtime.bootstrap import build_agent, default_ports


def operation(runs=None):
    return dict(op='region_transfer', from_role='a', to_role='b', runs=[[1, 1, 1]] if runs is None else runs)


def test_one_operation_replaces_two_full_masks_with_durable_idempotent_receipt(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        original_working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        first = read(agent, identity, 'before-transfer')
        moved = call(agent, identity, 'draft_batch', 'one-local-transfer', expected_revision=first['revision'],
                     operations=[operation()])
        assert moved['phase'] == 'flats' and moved['revision'] == 4
        assert moved['last_effect']['region_changed_pixels'] == moved['last_effect']['visual_changed_pixels'] == 1
        assert read(agent, identity, 'after-transfer')['region_runs'] == MOVED
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        assert call(resumed, identity, 'draft_batch', 'one-local-transfer', expected_revision=3,
                    operations=[operation()]) == moved
        assert read(resumed, identity, 'resumed-transfer')['region_runs_revision'] == 4
        assert read(resumed, identity, 'before-transfer')['region_runs'] == RUNS
        assert ports['graphics_store'].load(identity['document_id']) == original_working
        conflict = call(agent, identity, 'draft_batch', 'one-local-transfer', expected_revision=3,
                        operations=[operation([[1, 0, 0]])], ok=False)
        assert conflict['kind'] == 'conflict'
        denied = call(agent, identity, 'draft_advance', 'transfer-not-preview', expected_revision=4, ok=False)
        assert denied['kind'] == 'denied'
        preview(agent, identity, 'transferred-view')
        call(agent, identity, 'draft_advance', 'shading', expected_revision=4)
        for label, revision in [('details', 5), ('ready', 6)]:
            preview(agent, identity, label+'-view')
            call(agent, identity, 'draft_advance', label, expected_revision=revision)
        preview(agent, identity, 'final-view')
        receipt = call(agent, identity, 'draft_offer', 'offer', expected_revision=7)
        assert receipt['status'] == 'accepted' and receipt['applied']
        checkpoint = ports['graphics_store'].load(identity['document_id'])['session']
        assert len(checkpoint['undo']) == 1


def test_failed_late_transfer_and_legacy_overlap_report_saved_revision_without_effects(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        for request, ops, reason in [
            ('late-mismatch', [operation(), operation([[1, 2, 2]])], 'region_transfer_source_mismatch'),
            ('duplicate-donor', [operation(), operation()], 'region_transfer_source_mismatch'),
            ('late-legacy-overlap', [operation(), dict(op='region', role='b', runs=[[1, 0, 3]])], 'region_overlap'),
            ('old-overlap', [dict(op='region', role='b', runs=[[1, 1, 3]])], 'region_overlap')]:
            error = call(agent, identity, 'draft_batch', request, expected_revision=3, operations=ops, ok=False)
            assert error['kind'] == 'invalid_input' and error['hint']
            assert error['details']['reason'] == reason and error['details']['current_revision'] == 3
            assert error['details']['atomic'] and error['details']['draft_unchanged']
            assert ports['graphics_drafts'].load('draft_test') == before
            assert ports['graphics_store'].load(identity['document_id']) == working
        recovered = call(agent, identity, 'draft_batch', 'fresh-transfer', expected_revision=3, operations=[operation()])
        assert recovered['revision'] == 4


def test_persisted_empty_role_can_receive_again_and_replay_is_not_a_new_transfer(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        emptied = call(agent, identity, 'draft_batch', 'whole-donor', expected_revision=3,
                       operations=[operation([[1, 0, 1]])])
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        assert read(resumed, identity, 'assigned-empty')['region_runs'] == {'a': [], 'b': [[1, 0, 3]]}
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        denied = call(resumed, identity, 'draft_batch', 'empty-outgoing', expected_revision=4,
                      operations=[operation([[1, 0, 0]])], ok=False)
        assert denied['details']['reason'] == 'region_transfer_source_mismatch'
        assert denied['details']['current_revision'] == 4 and denied['details']['draft_unchanged']
        assert ports['graphics_drafts'].load('draft_test') == before
        returned = call(resumed, identity, 'draft_batch', 'receive-again', expected_revision=4,
                        operations=[dict(op='region_transfer', from_role='b', to_role='a', runs=[[1, 1, 1]])])
        assert returned['revision'] == 5 and returned['last_effect']['region_changed_pixels'] == 1
        assert read(resumed, identity, 'returned')['region_runs'] == {'a': [[1, 1, 1]], 'b': [[1, 0, 0], [1, 2, 3]]}
        saved = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        assert call(resumed, identity, 'draft_batch', 'whole-donor', expected_revision=3,
                    operations=[operation([[1, 0, 1]])]) == emptied
        assert ports['graphics_drafts'].load('draft_test') == saved
        denied = call(resumed, identity, 'draft_batch', 'whole-donor-new-request', expected_revision=5,
                      operations=[operation([[1, 0, 1]])], ok=False)
        assert denied['details']['unmatched_sample'] == [[0, 1]] and denied['details']['current_revision'] == 5
        assert ports['graphics_drafts'].load('draft_test') == saved


def test_guidance_discovers_selected_transfer_without_claiming_a_source_eraser():
    from python.modules.graphics.editor.skill import call as skill
    assert skill(dict(command='discover'))['version'] == '1.10.0'
    tools = skill(dict(command='load', section='tools'))['content']
    for phrase in ('region_transfer', 'from_role', 'to_role', 'region_changed_pixels', 'empty assigned mask',
                   'full-role replacement', 'source_erasure_supported:false'):
        assert phrase in tools


def run_stdio_region_transfer(tmp_path, executable=None):
    project = tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'cli', state_dir=str(tmp_path/'state'))
    agent = build_agent(str(project), 'cli', ports=ports)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='Selected transfer fixture', width=4, height=4)['identity']
    client = Stdio(project, tmp_path/'state', tmp_path/'mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Selected ownership editor', version='1'))
        resource = client.resource()
        draft_id = 'unapproved'
        def rpc(command, request, ok=True, **arguments):
            response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                identity=identity, draft_id=draft_id, request_id=request, **arguments))
            value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
            assert value['ok'] == ok, value
            return value['result'] if ok else value
        denied = rpc('draft_batch', 'unapproved-transfer', ok=False, expected_revision=0, operations=[operation()])
        assert denied['kind'] == 'unavailable' and client.resource()['consent'] == 'not_requested'
        prepared = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=0,
                          request_id='prepare', connection_id=resource['connection_id'])
        invoke(agent, ports, action='mcp_decision', identity=identity, connection_id=resource['connection_id'],
               ticket_id=prepared['scope']['ticket_id'], approved=True)
        draft_id = client.resource()['scope']['draft_id']
        rpc('draft_create', 'create', plan=PLAN)
        rpc('draft_batch', 'shape', expected_revision=0,
            operations=[dict(op='rectangle', rect=[0, 1, 4, 1], color=RED, filled=True)])
        rpc('draft_preview', 'view', query=dict(x=0, y=0, width=4, height=4))
        rpc('draft_advance', 'flats', expected_revision=1)
        rpc('draft_batch', 'roles', expected_revision=2,
            operations=[dict(op='region', role=name, runs=runs) for name, runs in RUNS.items()])
        saved = copy.deepcopy(ports['graphics_drafts'].load(draft_id))
        denied = rpc('draft_batch', 'late-duplicate', ok=False, expected_revision=3,
                     operations=[operation(), operation()])
        assert denied['kind'] == 'invalid_input' and denied['hint']
        assert denied['details']['current_revision'] == 3 and denied['details']['draft_unchanged']
        assert denied['details']['reason'] == 'region_transfer_source_mismatch'
        assert ports['graphics_drafts'].load(draft_id) == saved
        moved = rpc('draft_batch', 'selected-transfer', expected_revision=3, operations=[operation()])
        assert moved['revision'] == 4 and moved['last_effect']['region_changed_pixels'] == 1
        exact = rpc('draft_read', 'after', query=dict(include_region_runs=True))
        assert exact['region_runs'] == MOVED and exact['region_runs_revision'] == 4
        assert rpc('draft_batch', 'selected-transfer', expected_revision=3, operations=[operation()]) == moved
        denied = rpc('draft_advance', 'transfer-not-preview', ok=False, expected_revision=4)
        assert denied['kind'] == 'denied'
        assert rpc('draft_reject', 'reject')['status'] == 'rejected'
        assert not ports['graphics_store'].load(identity['document_id'])['dirty']
    finally:
        client.close()


def test_public_source_mcp_selected_transfer_and_atomic_recovery(tmp_path):
    run_stdio_region_transfer(tmp_path)


@pytest.mark.needs_live
def test_public_packaged_mcp_selected_transfer_and_atomic_recovery(tmp_path):
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    run_stdio_region_transfer(tmp_path, executable)


@pytest.mark.needs_live
def test_packaged_native_selected_transfer_consent_and_one_undo(tmp_path):
    """New selected transfer through real native consent, HTTP apply and history."""
    from tests.py.integration.test_graphics_turn import actions
    from tests.py.live.test_graphics_ai_native import wait_json
    from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    def interact(project, state):
        client = Stdio(project, state/'rebuild_state', tmp_path/'mcp.log', executable)
        try:
            client.rpc('initialize', clientInfo=dict(name='Native selected transfer acceptance', version='1'))
            resource = client.resource()
            assert resource['consent'] == 'not_requested' and 'scope' not in resource
            (project/'mcp_client.json').write_text(json.dumps(dict(connection_id=resource['connection_id'])), encoding='utf-8')
            identity = wait_json(project/'native-approved.json')['identity']
            scope = client.resource()['scope']
            assert scope['context']['identity'] == identity
            extra_revision = 0
            def rpc(command, request, ok=True, **arguments):
                response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                    identity=identity, draft_id=scope['draft_id'], request_id=request, **arguments))
                value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
                assert value['ok'] == ok, value
                return value['result'] if ok else value
            for command in actions(identity):
                args = copy.deepcopy(command)
                tool = args.pop('action')
                if tool == 'graphics_ai':
                    args['draft_id'] = scope['draft_id']
                    if 'expected_revision' in args:
                        args['expected_revision'] += scope['context']['revision']+extra_revision
                    if args['command'] == 'draft_create':
                        args['plan']['roles']['accent'] = [[240, 150, 30, 255]]*3
                        args['plan']['edit'] = dict(editable_runs=[[1, 1, 2], [2, 1, 2]], feedback='Preserve manual source.')
                    if args['command'] == 'draft_batch' and args['operations'][0]['op'] == 'region':
                        args['operations'] = [dict(op='region', role='body', runs=[[1, 1, 2], [2, 1, 1]]),
                                              dict(op='region', role='accent', runs=[[2, 2, 2]])]
                response = client.rpc('tools/call', name=tool, arguments=args)
                assert not response.get('isError'), response
                if args.get('command') == 'draft_create':
                    denied = rpc('draft_batch', 'protected-native-pixel', ok=False,
                        expected_revision=scope['context']['revision'],
                        operations=[dict(op='paint', points=[[0, 0]], size=1, color=[0, 0, 0, 255])])
                    assert denied['kind'] == 'denied' and denied['details']['draft_unchanged']
                if args.get('command') == 'draft_batch' and args['operations'][0]['op'] == 'region':
                    before = rpc('draft_read', 'before-native-transfer', query=dict(include_region_runs=True))
                    transfer = dict(op='region_transfer', from_role='body', to_role='accent', runs=[[1, 2, 2]])
                    denied = rpc('draft_batch', 'native-late-mismatch', ok=False,
                        expected_revision=before['revision'], operations=[transfer, transfer])
                    assert denied['details']['reason'] == 'region_transfer_source_mismatch' and denied['hint']
                    assert denied['details']['current_revision'] == before['revision'] and denied['details']['draft_unchanged']
                    unchanged = rpc('draft_read', 'after-native-refusal', query=dict(include_region_runs=True))
                    assert unchanged['revision'] == before['revision'] and unchanged['region_runs'] == before['region_runs']
                    moved = rpc('draft_batch', 'native-selected-transfer', expected_revision=before['revision'], operations=[transfer])
                    assert moved['last_effect']['region_changed_pixels'] == moved['last_effect']['visual_changed_pixels'] == 1
                    exact = rpc('draft_read', 'after-native-transfer', query=dict(include_region_runs=True))
                    assert exact['region_runs'] == {'body': [[1, 1, 1], [2, 1, 1]], 'accent': [[1, 2, 2], [2, 2, 2]]}
                    extra_revision += 1
                if args.get('command') == 'draft_offer':
                    receipt = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))['result']
                    assert receipt['applied'] and receipt['edit']['protected_pixels_unchanged']
                    assert receipt['edit']['changed_pixels'] == 4
            assert client.resource()['consent'] == 'applied'
            (project/'mcp_done.json').write_text('{}', encoding='utf-8')
            evidence = wait_json(project/'native-verified.json')
            assert evidence['one_undo'] and evidence['manual_preserved'] and evidence['native_consent']
        finally:
            client.close()
    run_native_roundtrip(tmp_path, 'ai_roundtrip', 'GRAPHICS_AI_NATIVE_STDIO_OK',
                         scenario_directory='graphics', editor_plugin=True, interaction=interact)
