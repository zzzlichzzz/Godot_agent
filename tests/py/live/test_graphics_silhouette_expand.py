"""Lossless flats expansion through source/package MCP and actual native consent."""
import copy
import json
import os
from base64 import b64decode
from hashlib import sha256
import pytest
from python.runtime.bootstrap import build_agent, default_ports
from tests.py.integration.test_graphics_ai import PLAN
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_graphics_stdio import Stdio

ADD = dict(op='silhouette_expand', role='body', runs=[[2, 2, 2]])
BLUE = [20, 60, 200, 255]
QUERY = dict(x=0, y=0, width=4, height=4)
EDIT = dict(editable_runs=[[1, 1, 2], [2, 1, 2]], feedback='Preserve every other pixel and all source layers.')


def checkpoint(path):
    envelope = json.loads(path.read_text('utf-8'))
    assert set(envelope) == {'payload', 'sha256'}
    raw = json.dumps(envelope['payload'], ensure_ascii=False, sort_keys=True,
                     separators=(',', ':'), allow_nan=False).encode('utf-8')
    assert sha256(raw).hexdigest() == envelope['sha256']
    return envelope['payload']


def rgba(view):
    return b''.join(bytes(view['palette'][index]) for row in view['indices'] for index in row)


def exercise(rpc, draft_value, draft_snapshot, working_snapshot, initial_revision):
    """Same independent geometry oracle for both synthetic and native approval."""
    working = working_snapshot()
    created = rpc('draft_create', 'expand-create', plan=dict(copy.deepcopy(PLAN), edit=copy.deepcopy(EDIT)))
    assert created['phase'] == 'silhouette' and created['revision'] == initial_revision and 'stage' not in created
    frozen_keys = ('editable_runs', 'feedback', 'baseline_rgba_sha256')
    frozen = {key: created['edit'][key] for key in frozen_keys}
    assert created['edit']['editable_pixels'] == 4 and created['edit']['protected_pixels'] == 12
    shaped = rpc('draft_batch', 'expand-shape', expected_revision=created['revision'],
                 operations=[dict(op='paint', points=[[1, 1], [2, 1], [1, 2]], size=1, color=[0, 0, 0, 255])])
    seen = rpc('draft_preview', 'expand-silhouette-view', query=QUERY)
    assert seen['revision'] == shaped['revision'] and seen['mask'] == ['0000', '0110', '0100', '0000']
    flats = rpc('draft_advance', 'expand-to-flats', expected_revision=seen['revision'])
    assert flats['phase'] == 'flats'
    colored = rpc('draft_batch', 'expand-color', expected_revision=flats['revision'],
                  operations=[dict(op='region', role='body', runs=[[1, 1, 2], [2, 1, 1]])])
    before = rpc('draft_preview', 'expand-before', query=QUERY)
    assert before['phase'] == 'flats' and before['revision'] == colored['revision']
    assert before['mask'] == ['0000', '0110', '0100', '0000'] and colored['uncovered_pixels'] == 0
    old = copy.deepcopy(draft_value()['workflow'])
    saved = draft_snapshot()
    protected = rpc('draft_batch', 'expand-protected', ok=False, expected_revision=before['revision'],
                    operations=[dict(ADD, runs=[[0, 0, 0]])])
    assert protected['kind'] == 'denied' and protected['details']['reason'] == 'protected_pixels_changed'
    assert protected['details']['protected_change_sample'] == [[0, 0]]
    assert protected['details']['atomic'] and protected['details']['draft_unchanged']
    assert protected['details']['current_revision'] == before['revision']
    assert draft_snapshot() == saved and working_snapshot() == working
    refused = rpc('draft_batch', 'expand-late-occupied', ok=False, expected_revision=before['revision'],
                  operations=[ADD, ADD])
    assert refused['kind'] == 'invalid_input' and refused['details']['reason'] == 'silhouette_expand_occupied'
    assert refused['details']['atomic'] and refused['details']['draft_unchanged']
    assert refused['details']['current_revision'] == before['revision']
    assert refused['details']['affected_count'] == 1 and refused['details']['affected_bounds'] == [2, 2, 3, 3]
    assert refused['details']['affected_sample'] == [[2, 2]] and not refused['details']['sample_truncated']
    assert draft_snapshot() == saved and working_snapshot() == working
    expanded = rpc('draft_batch', 'expand-once', expected_revision=before['revision'], operations=[ADD])
    assert expanded['phase'] == 'flats' and expanded['revision'] == before['revision']+1 and 'stage' not in expanded
    assert expanded['uncovered_pixels'] == 0 and expanded['last_effect']['visual_changed_pixels'] == 1
    assert expanded['last_effect']['source_layers_unchanged'] and not expanded['last_effect']['source_erasure_supported']
    assert expanded['comparison_pair'] == dict(from_revision=before['revision'], to_revision=expanded['revision'], phase='flats')
    new = draft_value()['workflow']
    assert new['phase'] == old['phase'] == 'flats'
    assert new['regions'] == dict(old['regions'], body=sorted(old['regions']['body']+[10]))
    assert {key: value for key, value in old['document'].items() if key not in ('revision', 'layers')} == {
        key: value for key, value in new['document'].items() if key not in ('revision', 'layers')}
    assert len(new['document']['layers']) == len(old['document']['layers']) == 6
    for previous, current in zip(old['document']['layers'], new['document']['layers']):
        assert {key: value for key, value in previous.items() if key != 'pixels'} == {
            key: value for key, value in current.items() if key != 'pixels'}
        expected = bytearray(b64decode(previous['pixels'], validate=True))
        if current['id'] in (new['layers']['silhouette'], new['layers']['flats']):
            expected[40:44] = bytes(BLUE)
        assert b64decode(current['pixels'], validate=True) == bytes(expected)
    saved = draft_snapshot()
    assert rpc('draft_batch', 'expand-once', expected_revision=before['revision'], operations=[ADD]) == expanded
    assert draft_snapshot() == saved and working_snapshot() == working
    denied = rpc('draft_advance', 'expand-unseen', ok=False, expected_revision=expanded['revision'])
    assert denied['kind'] == 'denied' and draft_snapshot() == saved
    after = rpc('draft_preview', 'expand-comparison', query=dict(QUERY, compare_to_revision=before['revision']))
    assert after['phase'] == 'flats' and after['revision'] == expanded['revision']
    assert after['mask'] == ['0000', '0110', '0110', '0000']
    assert after['comparison']['visual_changed_pixels'] == after['comparison']['region_changed_pixels'] == 1
    assert after['comparison']['visual_changed_runs'] == after['comparison']['region_changed_runs'] == [[2, 2, 2]]
    expected = bytearray(rgba(before)); expected[40:44] = bytes(BLUE)
    assert rgba(after) == bytes(expected)
    for view in (created, before, expanded, after):
        assert {key: view['edit'][key] for key in frozen_keys} == frozen
        assert view['edit']['protected_pixels_unchanged']
    current = expanded
    for phase in ('shading', 'details', 'ready'):
        if phase != 'shading':
            seen = rpc('draft_preview', 'expand-view-'+current['phase'], query=QUERY)
            assert seen['revision'] == current['revision']
        current = rpc('draft_advance', 'expand-to-'+phase, expected_revision=current['revision'])
        assert current['phase'] == phase and 'stage' not in current
    ready = rpc('draft_preview', 'expand-ready', query=QUERY)
    assert ready['phase'] == 'ready' and ready['revision'] == current['revision'] and rgba(ready) == rgba(after)
    assert working_snapshot() == working
    return dict(ready=ready, before=before, after=after, working=working, frozen=frozen)


def run_stdio_expansion(tmp_path, executable=None):
    project = tmp_path/'project'; project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'cli', state_dir=str(tmp_path/'state'))
    agent = build_agent(str(project), 'cli', ports=ports)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='Flats expansion fixture', width=4, height=4)['identity']
    client = Stdio(project, tmp_path/'state', tmp_path/'mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Flats expansion acceptance', version='1'))
        resource = client.resource(); draft_id = 'unapproved'
        def rpc(command, request, ok=True, **arguments):
            response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                identity=identity, draft_id=draft_id, request_id=request, **arguments))
            value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
            assert value['ok'] == ok and bool(response.get('isError')) == (not ok), value
            return value['result'] if ok else value
        assert rpc('draft_batch', 'unapproved-expand', ok=False, expected_revision=0, operations=[ADD])['kind'] == 'unavailable'
        assert client.resource()['consent'] == 'not_requested'
        prepared = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=0,
                          request_id='prepare', connection_id=resource['connection_id'])
        invoke(agent, ports, action='mcp_decision', identity=identity, connection_id=resource['connection_id'],
               ticket_id=prepared['scope']['ticket_id'], approved=True)
        draft_id = client.resource()['scope']['draft_id']
        def draft(): return copy.deepcopy(ports['graphics_drafts'].load(draft_id))
        def saved(): return json.dumps(draft(), sort_keys=True, separators=(',', ':'), allow_nan=False)
        def working(): return copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        result = exercise(rpc, draft, saved, working, 0)
        assert rpc('draft_reject', 'expand-reject')['status'] == 'rejected'
        assert working() == result['working']
    finally:
        client.close()


def test_source_mcp_flats_expansion_preserves_old_pixels_and_authority(tmp_path):
    run_stdio_expansion(tmp_path)


@pytest.mark.needs_live
def test_packaged_mcp_flats_expansion_preserves_old_pixels_and_authority(tmp_path):
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable: pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    run_stdio_expansion(tmp_path, executable)


@pytest.mark.needs_live
def test_packaged_native_flats_expansion_consent_and_one_undo_redo(tmp_path):
    from tests.py.live.test_graphics_ai_native import wait_json
    from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable: pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    proof = {}
    def interact(project, state):
        client = Stdio(project, state/'rebuild_state', tmp_path/'mcp.log', executable)
        try:
            client.rpc('initialize', clientInfo=dict(name='Native flats expansion acceptance', version='1'))
            resource = client.resource()
            assert resource['consent'] == 'not_requested' and 'scope' not in resource
            (project/'mcp_client.json').write_text(json.dumps(dict(connection_id=resource['connection_id'])), encoding='utf-8')
            identity = wait_json(project/'native-approved.json')['identity']
            approved = client.resource(); assert approved['consent'] == 'approved'
            scope = approved['scope']; context = scope['context']
            assert context['identity'] == identity and (context['width'], context['height'], context['revision']) == (4, 4, 1)
            root = state/'rebuild_state'/'cli'/'graphics'/identity['project_id']
            working_path = root/(identity['document_id']+'.json')
            draft_path = root/'drafts'/(scope['draft_id']+'.json')
            source = checkpoint(working_path)['session']['document']
            assert source['revision'] == 1 and len(source['layers']) == 1
            assert b64decode(source['layers'][0]['pixels'], validate=True) == bytes([255, 0, 0, 255])+bytes(60)
            def rpc(command, request, ok=True, **arguments):
                response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                    identity=identity, draft_id=scope['draft_id'], request_id=request, **arguments))
                value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
                assert value['ok'] == ok and bool(response.get('isError')) == (not ok), value
                return value['result'] if ok else value
            result = exercise(rpc, lambda: checkpoint(draft_path), draft_path.read_bytes, working_path.read_bytes, 1)
            ready = result['ready']
            accepted = rpc('draft_offer', 'expand-offer', expected_revision=ready['revision'])
            assert accepted['status'] == 'accepted' and accepted['applied'] and accepted['working_revision'] == 2
            assert accepted['edit']['changed_pixels'] == 4 and accepted['edit']['protected_pixels_unchanged']
            assert {key: accepted['edit'][key] for key in result['frozen']} == result['frozen']
            applied = checkpoint(working_path)['session']['document']
            assert applied['revision'] == 2 and len(applied['layers']) == 6
            assert client.resource()['consent'] == 'applied'
            (project/'mcp_done.json').write_text('{}', encoding='utf-8')
            evidence = wait_json(project/'native-verified.json')
            assert evidence == dict(one_undo=True, manual_preserved=True, native_consent=True)
            session = checkpoint(working_path)['session']; document = session['document']
            assert document['revision'] == 4 and len(document['layers']) == 6
            assert dict(document, revision=applied['revision']) == applied
            assert len(session['undo']) == 2 and not session['redo']
            undone = session['undo'][-1]
            assert undone['revision'] == 3 and undone['layers'] == source['layers']
            assert document['layers'][0] == source['layers'][0]
            receipts = {key: item[1] for key, item in session['receipts']}
            assert sorted(item['revision'] for item in receipts.values()) == [1, 2, 3, 4]
            assert receipts['ai_'+scope['draft_id'][:60]]['revision'] == 2
            silhouette = bytearray(64); flats = bytearray(64)
            for y, x in ((1, 1), (1, 2), (2, 1), (2, 2)):
                at = (y*4+x)*4; flats[at:at+4] = bytes(BLUE)
                silhouette[at:at+4] = bytes(BLUE if (y, x) == (2, 2) else [0, 0, 0, 255])
            assert b64decode(document['layers'][1]['pixels'], validate=True) == bytes(silhouette)
            assert b64decode(document['layers'][2]['pixels'], validate=True) == bytes(flats)
            proof.update(schema_version=1, native_receipt='native-verified.json', operation=ADD,
                before={key: result['before'][key] for key in ('revision', 'phase', 'mask', 'palette', 'indices')},
                after={key: result['after'][key] for key in ('revision', 'phase', 'mask', 'palette', 'indices')},
                apply_revision=2, undo_revision=3, redo_revision=4, source_layers_unchanged=True,
                one_undo=True, manual_preserved=True, native_consent=True)
        finally:
            client.close()
    run_native_roundtrip(tmp_path, 'ai_roundtrip', 'GRAPHICS_AI_NATIVE_STDIO_OK',
                         scenario_directory='graphics', editor_plugin=True, interaction=interact)
    assert proof
    (tmp_path/'project'/'silhouette-expand-verified.json').write_text(
        json.dumps(proof, sort_keys=True, separators=(',', ':')), encoding='utf-8')
