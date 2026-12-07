"""A silhouette move uses the ordinary dispatcher, WAL, revision and preview gates."""
import copy
import json
import os
import pytest
from tests.py.integration.test_graphics_ai import drawing, call, preview, PLAN
from tests.py.integration.test_graphics_publication import invoke
from python.runtime.bootstrap import build_agent, default_ports
from tests.py.integration.test_graphics_stdio import Stdio

MOVE = dict(op='silhouette_move', runs=[[1, 1, 2]], dx=0, dy=1)
SHAPE = dict(op='rectangle', rect=[1, 1, 2, 1], color=[20, 60, 200, 255], filled=True)


def seeded(agent, identity):
    created = call(agent, identity, 'draft_create', 'create', plan=PLAN)
    assert created['phase'] == 'silhouette' and created['revision'] == 0 and 'stage' not in created
    call(agent, identity, 'draft_batch', 'shape', expected_revision=0, operations=[SHAPE])


def test_move_persists_replays_compares_and_requires_a_fresh_preview(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        seeded(agent, identity)
        preview(agent, identity, 'before')
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        moved = call(agent, identity, 'draft_batch', 'move', expected_revision=1, operations=[MOVE])
        assert moved['phase'] == 'silhouette' and moved['revision'] == 2
        assert moved['last_effect']['visual_changed_pixels'] == moved['last_effect']['draft_changed_pixels'] == 4
        assert moved['comparison_pair'] == dict(from_revision=1, to_revision=2, phase='silhouette')
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        saved = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        assert call(resumed, identity, 'draft_batch', 'move', expected_revision=1, operations=[MOVE]) == moved
        assert ports['graphics_drafts'].load('draft_test') == saved
        conflict = call(resumed, identity, 'draft_batch', 'move', expected_revision=1,
                        operations=[dict(MOVE, dy=0)], ok=False)
        assert conflict['kind'] == 'conflict'
        assert call(resumed, identity, 'draft_advance', 'not-seen', expected_revision=2, ok=False)['kind'] == 'denied'
        viewed = call(resumed, identity, 'draft_preview', 'compared',
                      query=dict(x=0, y=0, width=4, height=4, compare_to_revision=1))
        assert viewed['mask'] == ['0000', '0000', '0110', '0000']
        assert viewed['comparison']['visual_changed_pixels'] == 4
        assert ports['graphics_store'].load(identity['document_id']) == working
        assert call(resumed, identity, 'draft_advance', 'flats', expected_revision=2)['phase'] == 'flats'


@pytest.mark.parametrize('tail,reason', [
    pytest.param([MOVE], 'silhouette_move_source_empty', id='source-empty'),
    pytest.param([dict(MOVE, runs=[[2, 1, 2]], dy=-3)],
                 'silhouette_move_out_of_bounds', id='out-of-bounds'),
    pytest.param([dict(op='paint', points=[[1, 3]], size=1, color=[20, 60, 200, 255]),
                  dict(MOVE, runs=[[2, 1, 2]], dy=1)],
                 'silhouette_move_destination_occupied', id='occupied'),
])
def test_late_failure_preserves_receipts_inspection_pair_and_working_art(tmp_path, tail, reason):
    with drawing(tmp_path) as (agent, ports, identity):
        seeded(agent, identity)
        preview(agent, identity, 'before')
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        failed = call(agent, identity, 'draft_batch', 'late', expected_revision=1,
                      operations=[MOVE, *tail], ok=False)
        assert failed['details']['reason'] == reason
        assert failed['details']['atomic'] and failed['details']['draft_unchanged']
        assert failed['details']['current_revision'] == 1
        assert ports['graphics_drafts'].load('draft_test') == before
        assert ports['graphics_store'].load(identity['document_id']) == working
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        recovered = call(resumed, identity, 'draft_batch', 'recovered', expected_revision=1, operations=[MOVE])
        assert recovered['revision'] == 2 and 'late' not in ports['graphics_drafts'].load('draft_test')['receipts']


def test_completed_moved_silhouette_applies_one_undo_and_redo_without_erasing_source(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        original = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        seeded(agent, identity)
        call(agent, identity, 'draft_batch', 'move', expected_revision=1, operations=[MOVE])
        preview(agent, identity, 'silhouette')
        call(agent, identity, 'draft_advance', 'flats', expected_revision=2)
        call(agent, identity, 'draft_batch', 'color', expected_revision=3,
             operations=[dict(op='region', role='body', runs=[[2, 1, 2]])])
        for phase, revision in [('shading', 4), ('details', 5), ('ready', 6)]:
            preview(agent, identity, 'view-'+phase)
            call(agent, identity, 'draft_advance', phase, expected_revision=revision)
        preview(agent, identity, 'ready-view')
        accepted = call(agent, identity, 'draft_offer', 'offer', expected_revision=7)
        assert accepted['applied'] and accepted['working_revision'] == 1
        current = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        assert len(current['session']['undo']) == 1
        assert current['session']['document']['layers'][0] == original['session']['document']['layers'][0]
    invoke(agent, ports, action='undo', identity=identity, expected_revision=1, request_id='undo')
    undone = ports['graphics_store'].load(identity['document_id'])
    assert undone['session']['document']['layers'] == original['session']['document']['layers']
    invoke(agent, ports, action='redo', identity=identity, expected_revision=2, request_id='redo')
    redone = ports['graphics_store'].load(identity['document_id'])
    assert redone['session']['document']['layers'] == current['session']['document']['layers']


def run_stdio_silhouette_move(tmp_path, executable=None):
    project = tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'cli', state_dir=str(tmp_path/'state'))
    agent = build_agent(str(project), 'cli', ports=ports)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='Private silhouette move fixture', width=4, height=4)['identity']
    working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
    client = Stdio(project, tmp_path/'state', tmp_path/'mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Private silhouette mover', version='1'))
        resource = client.resource()
        draft_id = 'unapproved'
        def rpc(command, request, ok=True, **arguments):
            response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                identity=identity, draft_id=draft_id, request_id=request, **arguments))
            value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
            assert value['ok'] == ok, value
            return value['result'] if ok else value
        assert rpc('draft_batch', 'unapproved-move', ok=False,
                   expected_revision=0, operations=[MOVE])['kind'] == 'unavailable'
        assert client.resource()['consent'] == 'not_requested'
        prepared = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=0,
                          request_id='prepare', connection_id=resource['connection_id'])
        invoke(agent, ports, action='mcp_decision', identity=identity,
               connection_id=resource['connection_id'], ticket_id=prepared['scope']['ticket_id'], approved=True)
        draft_id = client.resource()['scope']['draft_id']
        created = rpc('draft_create', 'create', plan=PLAN)
        assert created['phase'] == 'silhouette' and created['revision'] == 0 and 'stage' not in created
        rpc('draft_batch', 'shape', expected_revision=0, operations=[SHAPE])
        before = copy.deepcopy(ports['graphics_drafts'].load(draft_id))
        for number, operations, reason in [
            (1, [dict(MOVE, runs=[[0, 0, 0]])], 'silhouette_move_source_empty'),
            (2, [dict(MOVE, dy=-2)], 'silhouette_move_out_of_bounds'),
            (3, [dict(op='paint', points=[[1, 2]], size=1, color=[20, 60, 200, 255]), MOVE],
             'silhouette_move_destination_occupied'),
        ]:
            error = rpc('draft_batch', 'refused-'+str(number), ok=False,
                        expected_revision=1, operations=operations)
            assert error['kind'] == 'invalid_input' and error['details']['reason'] == reason
            assert error['details']['atomic'] and error['details']['draft_unchanged']
            assert error['details']['current_revision'] == 1
            assert ports['graphics_drafts'].load(draft_id) == before
        moved = rpc('draft_batch', 'move', expected_revision=1, operations=[MOVE])
        assert moved['revision'] == 2 and moved['last_effect']['draft_changed_pixels'] == 4
        assert rpc('draft_batch', 'move', expected_revision=1, operations=[MOVE]) == moved
        seen = rpc('draft_preview', 'seen', query=dict(x=0, y=0, width=4, height=4, compare_to_revision=1))
        assert seen['mask'] == ['0000', '0000', '0110', '0000']
        assert seen['comparison']['visual_changed_pixels'] == 4
        assert rpc('draft_reject', 'reject')['status'] == 'rejected'
        assert ports['graphics_store'].load(identity['document_id']) == working
    finally:
        client.close()


def test_public_source_mcp_silhouette_move_and_atomic_recovery(tmp_path):
    run_stdio_silhouette_move(tmp_path)


@pytest.mark.needs_live
def test_public_packaged_mcp_silhouette_move_and_atomic_recovery(tmp_path):
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    run_stdio_silhouette_move(tmp_path, executable)


@pytest.mark.needs_live
def test_packaged_native_silhouette_move_consent_and_one_undo_redo(tmp_path):
    """Public packaged MCP move, native pixel consent, HTTP apply and native history."""
    from base64 import b64decode
    from hashlib import sha256
    from tests.py.live.test_graphics_ai_native import wait_json
    from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    proof = {}
    def interact(project, state):
        client = Stdio(project, state/'rebuild_state', tmp_path/'mcp.log', executable)
        try:
            client.rpc('initialize', clientInfo=dict(name='Native silhouette move acceptance', version='1'))
            resource = client.resource()
            assert resource['consent'] == 'not_requested' and 'scope' not in resource
            (project/'mcp_client.json').write_text(json.dumps(dict(connection_id=resource['connection_id'])), encoding='utf-8')
            identity = wait_json(project/'native-approved.json')['identity']
            approved = client.resource()
            assert approved['consent'] == 'approved'
            scope = approved['scope']; context = scope['context']
            assert context['identity'] == identity
            assert (context['width'], context['height'], context['revision']) == (4, 4, 1)
            root = state/'rebuild_state'/'cli'/'graphics'/identity['project_id']
            working_path = root/(identity['document_id']+'.json')
            draft_path = root/'drafts'/(scope['draft_id']+'.json')
            def checkpoint(path):
                envelope = json.loads(path.read_text('utf-8'))
                raw = json.dumps(envelope['payload'], ensure_ascii=False, sort_keys=True,
                                 separators=(',', ':'), allow_nan=False).encode('utf-8')
                assert sha256(raw).hexdigest() == envelope['sha256']
                return envelope['payload']
            source = checkpoint(working_path)['session']['document']
            assert source['revision'] == context['revision'] and len(source['layers']) == 1
            assert b64decode(source['layers'][0]['pixels'], validate=True) == bytes([255, 0, 0, 255])+bytes(60)
            working = working_path.read_bytes()
            def rpc(command, request, ok=True, **arguments):
                response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                    identity=identity, draft_id=scope['draft_id'], request_id=request, **arguments))
                value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
                assert value['ok'] == ok and bool(response.get('isError')) == (not ok), value
                return value['result'] if ok else value
            move = dict(op='silhouette_move', runs=[[0, 1, 2], [1, 1, 2]], dx=0, dy=1)
            edit = dict(editable_runs=[[0, 1, 2], [1, 1, 2], [2, 1, 2]], feedback='Preserve the red manual source.')
            created = rpc('draft_create', 'native-create', plan=dict(copy.deepcopy(PLAN), edit=edit))
            assert created['phase'] == 'silhouette' and 'stage' not in created
            assert created['revision'] == context['revision']
            frozen_keys = ('editable_runs', 'feedback', 'baseline_rgba_sha256')
            frozen = {key: created['edit'][key] for key in frozen_keys}
            assert created['edit']['editable_runs'] == edit['editable_runs']
            assert created['edit']['editable_pixels'] == 6 and created['edit']['protected_pixels'] == 10
            saved = draft_path.read_bytes()
            denied = rpc('draft_batch', 'protected-native-pixel', ok=False, expected_revision=created['revision'],
                operations=[dict(op='paint', points=[[0, 0]], size=1, color=[0, 0, 0, 255])],
                query=dict(editable_runs=[[0, 0, 3], [1, 0, 3], [2, 0, 3], [3, 0, 3]]))
            assert denied['kind'] == 'denied' and denied['hint']
            assert denied['details']['reason'] == 'protected_pixels_changed'
            assert denied['details']['protected_change_sample'] == [[0, 0]]
            assert denied['details']['atomic'] and denied['details']['draft_unchanged']
            assert denied['details']['current_revision'] == created['revision']
            assert draft_path.read_bytes() == saved and working_path.read_bytes() == working
            shaped = rpc('draft_batch', 'native-shape', expected_revision=created['revision'],
                operations=[dict(op='rectangle', rect=[1, 0, 2, 2], color=[0, 0, 0, 255], filled=True)])
            query = dict(x=0, y=0, width=4, height=4)
            before = rpc('draft_preview', 'native-before-move', query=query)
            assert before['phase'] == 'silhouette' and before['revision'] == shaped['revision']
            assert before['mask'] == ['0110', '0110', '0000', '0000']
            assert before['palette'] == [[255, 0, 0, 255], [0, 0, 0, 255], [0, 0, 0, 0]]
            assert before['indices'] == [[0, 1, 1, 2], [2, 1, 1, 2], [2, 2, 2, 2], [2, 2, 2, 2]]
            saved = draft_path.read_bytes()
            denied = rpc('draft_batch', 'native-late-empty', ok=False,
                         expected_revision=before['revision'], operations=[move, move])
            assert denied['kind'] == 'invalid_input' and denied['hint']
            assert denied['details']['reason'] == 'silhouette_move_source_empty'
            assert denied['details']['atomic'] and denied['details']['draft_unchanged']
            assert denied['details']['current_revision'] == before['revision']
            assert draft_path.read_bytes() == saved and working_path.read_bytes() == working
            unchanged = rpc('draft_preview', 'native-after-refusal', query=query)
            for key in ('revision', 'phase', 'mask', 'palette', 'indices', 'edit'):
                assert unchanged[key] == before[key]
            moved = rpc('draft_batch', 'native-move', expected_revision=before['revision'], operations=[move])
            assert moved['phase'] == 'silhouette' and moved['revision'] == before['revision']+1 and 'stage' not in moved
            assert moved['last_effect']['visual_changed_pixels'] == moved['last_effect']['draft_changed_pixels'] == 4
            assert moved['last_effect']['source_layers_unchanged'] and not moved['last_effect']['source_erasure_supported']
            assert moved['comparison_pair'] == dict(from_revision=before['revision'], to_revision=moved['revision'], phase='silhouette')
            saved = draft_path.read_bytes()
            assert rpc('draft_batch', 'native-move', expected_revision=before['revision'], operations=[move]) == moved
            assert draft_path.read_bytes() == saved and working_path.read_bytes() == working
            denied = rpc('draft_advance', 'native-not-previewed', ok=False, expected_revision=moved['revision'])
            assert denied['kind'] == 'denied' and draft_path.read_bytes() == saved
            after = rpc('draft_preview', 'native-after-move', query=dict(query, compare_to_revision=before['revision']))
            assert after['phase'] == 'silhouette' and after['revision'] == moved['revision']
            assert after['mask'] == ['0000', '0110', '0110', '0000']
            assert after['palette'] == [[255, 0, 0, 255], [0, 0, 0, 0], [0, 0, 0, 255]]
            assert after['indices'] == [[0, 1, 1, 1], [1, 2, 2, 1], [1, 2, 2, 1], [1, 1, 1, 1]]
            assert after['comparison']['visual_changed_pixels'] == 4
            assert after['comparison']['visual_changed_runs'] == [[0, 1, 2], [2, 1, 2]]
            for view in (before, unchanged, moved, after):
                assert {key: view['edit'][key] for key in frozen_keys} == frozen
                assert view['edit']['protected_pixels_unchanged']
            current = rpc('draft_advance', 'native-flats', expected_revision=after['revision'])
            assert current['phase'] == 'flats'
            current = rpc('draft_batch', 'native-body', expected_revision=current['revision'],
                          operations=[dict(op='region', role='body', runs=[[1, 1, 2], [2, 1, 2]])])
            assert current['phase'] == 'flats' and current['uncovered_pixels'] == 0
            for phase in ('shading', 'details', 'ready'):
                seen = rpc('draft_preview', 'native-view-'+current['phase'], query=query)
                assert seen['revision'] == current['revision']
                current = rpc('draft_advance', 'native-to-'+phase, expected_revision=seen['revision'])
                assert current['phase'] == phase and 'stage' not in current
            ready = rpc('draft_preview', 'native-view-ready', query=query)
            assert ready['phase'] == 'ready' and ready['revision'] == current['revision']
            assert ready['palette'][ready['indices'][1][1]] == [20, 60, 200, 255]
            assert working_path.read_bytes() == working
            accepted = rpc('draft_offer', 'native-offer', expected_revision=ready['revision'])
            assert accepted['status'] == 'accepted' and accepted['applied']
            assert accepted['working_revision'] == context['revision']+1 == 2
            assert {key: accepted['edit'][key] for key in frozen_keys} == frozen
            assert accepted['edit']['protected_pixels_unchanged'] and accepted['edit']['changed_pixels'] == 4
            applied = checkpoint(working_path)['session']['document']
            assert applied['revision'] == accepted['working_revision'] and len(applied['layers']) == 6
            assert client.resource()['consent'] == 'applied'
            (project/'mcp_done.json').write_text('{}', encoding='utf-8')
            evidence = wait_json(project/'native-verified.json')
            assert evidence['one_undo'] and evidence['manual_preserved'] and evidence['native_consent']
            session = checkpoint(working_path)['session']; document = session['document']
            assert document['revision'] == 4 and len(document['layers']) == 6
            assert dict(document, revision=applied['revision']) == applied
            assert len(session['undo']) == 2 and not session['redo']
            undone = session['undo'][-1]
            assert undone['revision'] == 3 and undone['layers'] == source['layers']
            assert document['layers'][0] == applied['layers'][0] == source['layers'][0]
            receipts = {key: item[1] for key, item in session['receipts']}
            assert sorted(item['revision'] for item in receipts.values()) == [1, 2, 3, 4]
            assert receipts['ai_'+scope['draft_id'][:60]]['revision'] == applied['revision']
            for index, color in ((1, [0, 0, 0, 255]), (2, [20, 60, 200, 255])):
                expected = bytearray(64)
                for y in (1, 2):
                    for x in (1, 2): expected[(y*4+x)*4:(y*4+x+1)*4] = bytes(color)
                assert b64decode(document['layers'][index]['pixels'], validate=True) == bytes(expected)
            proof.update(schema_version=1, native_receipt='native-verified.json', move=move,
                before={key: before[key] for key in ('revision', 'mask', 'palette', 'indices')},
                after={key: after[key] for key in ('revision', 'mask', 'palette', 'indices')},
                apply_revision=applied['revision'], undo_revision=undone['revision'], redo_revision=document['revision'],
                one_undo=evidence['one_undo'], manual_preserved=evidence['manual_preserved'], native_consent=evidence['native_consent'])
        finally:
            client.close()
    run_native_roundtrip(tmp_path, 'ai_roundtrip', 'GRAPHICS_AI_NATIVE_STDIO_OK',
                         scenario_directory='graphics', editor_plugin=True, interaction=interact)
    assert proof
    (tmp_path/'project'/'silhouette-move-verified.json').write_text(
        json.dumps(proof, sort_keys=True, separators=(',', ':')), encoding='utf-8')
