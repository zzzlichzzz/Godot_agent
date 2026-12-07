"""Durable latest-batch comparison and local refusal through the public dispatcher."""
import copy
import json
import os
from base64 import b64decode
import pytest
from python.formats.png import decode
from tests.py.integration.test_graphics_ai import drawing, call, preview
from tests.py.integration.test_graphics_region_readback import flats
from tests.py.integration.test_graphics_region_transfer import operation
from python.runtime.bootstrap import build_agent

QUERY = dict(x=0, y=0, width=4, height=4, compare_to_revision=3)


def assert_transported_panels(path, canvas_size, point, scale, before, after, *, owners=True):
    width, height, raw = decode(path.read_bytes())
    panel_width, panel_height = (side*scale for side in canvas_size)
    assert (width, height) == (panel_width*2, panel_height*2)
    colors = [before, after, [255, 0, 255, 255] if before != after else [0, 0, 0, 0],
              [0, 255, 255, 255] if owners else [0, 0, 0, 0]]
    for index, color in enumerate(colors):
        left, top = (index % 2)*panel_width+point[0]*scale, (index//2)*panel_height+point[1]*scale
        for y in range(top, top+scale):
            for x in range(left, left+scale):
                assert list(raw[(y*width+x)*4:(y*width+x+1)*4]) == color


def test_latest_pair_persists_restarts_replays_and_does_not_fabricate_seen_tiles(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        moved = call(agent, identity, 'draft_batch', 'local', expected_revision=3, operations=[operation()],
                     query=dict(editable_runs=[[1, 1, 1]]))
        assert moved['comparison_pair'] == dict(from_revision=3, to_revision=4, phase='flats')
        current = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        shown = call(resumed, identity, 'draft_preview', 'compare', query=QUERY)
        assert shown['comparison']['visual_changed_pixels'] == shown['comparison']['region_changed_pixels'] == 1
        saved = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        assert call(resumed, identity, 'draft_preview', 'compare', query=QUERY) == shown
        assert ports['graphics_drafts'].load('draft_test') == saved
        assert ports['graphics_store'].load(identity['document_id']) == current
        advanced = call(agent, identity, 'draft_advance', 'advance', expected_revision=4)
        assert 'comparison_pair' not in advanced
        assert call(agent, identity, 'draft_preview', 'compare', query=QUERY) == shown
        error = call(agent, identity, 'draft_preview', 'new-stale-compare', query=QUERY, ok=False)
        assert error['kind'] == 'unavailable' and error['hint']


def test_failed_batch_keeps_prior_comparison_receipts_and_saved_revision(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        call(agent, identity, 'draft_batch', 'local', expected_revision=3, operations=[operation()])
        saved = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        reverse = dict(op='region_transfer', from_role='b', to_role='a', runs=[[1, 1, 2]])
        error = call(agent, identity, 'draft_batch', 'escapes', expected_revision=4, operations=[reverse],
                     query=dict(editable_runs=[[1, 1, 1]]), ok=False)
        assert error['kind'] == 'denied' and error['details']['reason'] == 'local_edit_escaped'
        assert error['details']['current_revision'] == 4 and error['details']['draft_unchanged']
        assert ports['graphics_drafts'].load('draft_test') == saved
        shown = call(agent, identity, 'draft_preview', 'prior-pair', query=QUERY)
        assert (shown['comparison']['from_revision'], shown['comparison']['to_revision']) == (3, 4)
        fixed = call(agent, identity, 'draft_batch', 'fixed', expected_revision=4,
                     operations=[dict(reverse, runs=[[1, 1, 1]])], query=dict(editable_runs=[[1, 1, 1]]))
        assert fixed['comparison_pair']['from_revision'] == 4
        assert call(agent, identity, 'draft_preview', 'old-base', query=QUERY, ok=False)['kind'] == 'stale_plan'


def test_canvas_comparison_persists_only_addressed_tile_inspection(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        call(agent, identity, 'draft_batch', 'move', expected_revision=3, operations=[operation()])
        query = dict(x=0, y=0, width=2, height=2, view='canvas', compare_to_revision=3)
        shown = call(agent, identity, 'draft_preview', 'partial-board', query=query)
        assert shown['image_rect'] == dict(x=0, y=0, width=4, height=4)
        saved = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        assert saved['seen_revision'] == 4 and saved['seen'] == [0, 1, 4, 5]
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        denied = call(resumed, identity, 'draft_advance', 'unseen', expected_revision=4, ok=False)
        assert denied['kind'] == 'denied' and ports['graphics_drafts'].load('draft_test') == saved
        for x, y in [(2, 0), (0, 2), (2, 2)]:
            call(resumed, identity, 'draft_preview', f'board-{x}-{y}', query=dict(query, x=x, y=y))
        assert call(resumed, identity, 'draft_advance', 'seen', expected_revision=4)['phase'] == 'shading'


def test_details_hidden_escape_preserves_prior_pair_receipts_inspection_and_working_art(tmp_path):
    from tests.py.integration.test_graphics_region_readback import RED
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        preview(agent, identity, 'flat-view')
        call(agent, identity, 'draft_advance', 'shade', expected_revision=3)
        preview(agent, identity, 'shade-view')
        call(agent, identity, 'draft_advance', 'details', expected_revision=4)
        paint = dict(op='paint', points=[[0, 1]], color=RED, size=1)
        call(agent, identity, 'draft_batch', 'good-detail', expected_revision=5,
             operations=[paint], query=dict(editable_runs=[[1, 0, 0]]))
        call(agent, identity, 'draft_preview', 'detail-pair', query=dict(QUERY, compare_to_revision=5))
        saved = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        error = call(agent, identity, 'draft_batch', 'hidden-escape', expected_revision=6,
                     operations=[dict(paint, points=[[1, 1]])], query=dict(editable_runs=[[1, 0, 0]]), ok=False)
        assert error['kind'] == 'denied' and error['details']['reason'] == 'local_edit_escaped'
        assert error['details']['outside_sample'] == [[1, 1]]
        assert error['details']['current_revision'] == 6 and error['details']['draft_unchanged']
        assert ports['graphics_drafts'].load('draft_test') == saved
        assert ports['graphics_store'].load(identity['document_id']) == working
        assert saved['comparison_base']['from_revision'] == 5
        assert all('comparison_base' not in stage for stage in saved['stages'])


def test_back_and_reject_clear_baseline_without_checkpoint_chains(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        saved = ports['graphics_drafts'].load('draft_test')
        assert saved['comparison_base']['from_revision'] == 2
        assert all('comparison_base' not in stage for stage in saved['stages'])
        result = call(agent, identity, 'draft_back', 'back', expected_revision=3)
        assert 'comparison_pair' not in result
        assert 'comparison_base' not in ports['graphics_drafts'].load('draft_test')
        call(agent, identity, 'draft_batch', 'new-baseline', expected_revision=4,
             operations=[dict(op='paint', points=[[1, 1]], color=[0, 0, 0, 255], size=1)])
        assert 'comparison_base' in ports['graphics_drafts'].load('draft_test')
        rejected = call(agent, identity, 'draft_reject', 'reject')
        assert 'comparison_pair' not in rejected
        assert 'comparison_base' not in ports['graphics_drafts'].load('draft_test')


@pytest.mark.parametrize('query', [{}, {'editable_runs': None}, {'editable_runs': []},
                                  {'editable_runs': [[1, 1, 1]], 'PRIVATE_VALUE': 'DO_NOT_ECHO'}])
def test_local_query_invalidity_is_atomic_and_does_not_leak_unknown_values(tmp_path, query):
    import json
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        saved = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        error = call(agent, identity, 'draft_batch', 'bad-query', expected_revision=3,
                     operations=[operation()], query=query, ok=False)
        assert error['kind'] == 'invalid_input' and 'PRIVATE_VALUE' not in json.dumps(error)
        assert ports['graphics_drafts'].load('draft_test') == saved


def test_discovery_exposes_optional_local_guard_and_exact_comparison_presentation():
    from python.modules.graphics.editor.skill import call as skill
    discover = skill(dict(command='discover'))
    assert discover['version'] == '1.10.0'
    assert discover['command_fields']['draft_batch']['optional_fields'] == ['query']
    tools = skill(dict(command='load', section='tools'))['content']
    review = skill(dict(command='load', section='review'))['content']
    for token in ('compare_to_revision', 'editable_runs', 'comparison_pair', 'latest successful batch', 'not arbitrary history'):
        assert token in tools
    for token in ('comparison_2x2', 'ownership_changes', 'not the artwork', 'not an artistic score'):
        assert token in review


def run_stdio_comparison(tmp_path, executable=None):
    from python.runtime.bootstrap import default_ports
    from tests.py.integration.test_graphics_publication import invoke
    from tests.py.integration.test_graphics_stdio import Stdio
    project = tmp_path/'project'; project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'cli', state_dir=str(tmp_path/'state'))
    agent = build_agent(str(project), 'cli', ports=ports)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='Native32 comparison fixture', width=32, height=32)['identity']
    from python.modules.graphics.editor.tests.test_revision_comparison import TEAL, AMBER
    client = Stdio(project, tmp_path/'state', tmp_path/'mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Public comparison fixture', version='1'))
        resource = client.resource(); draft_id = 'unapproved'
        def rpc(command, request, ok=True, **arguments):
            response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                identity=identity, draft_id=draft_id, request_id=request, **arguments))
            value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
            assert value['ok'] == ok, value
            if command == 'draft_preview' and ok:
                images = [part for part in response['content'] if part['type'] == 'image']
                assert len(images) == 1
                (tmp_path/(request+'.png')).write_bytes(b64decode(images[0]['data'], validate=True))
            return value['result'] if ok else value
        canvas = dict(x=0, y=0, width=32, height=32)
        denied = rpc('draft_preview', 'unapproved', ok=False, query=dict(canvas, compare_to_revision=0))
        assert denied['kind'] == 'unavailable' and client.resource()['consent'] == 'not_requested'
        prepared = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=0,
                          request_id='prepare', connection_id=resource['connection_id'])
        invoke(agent, ports, action='mcp_decision', identity=identity, connection_id=resource['connection_id'],
               ticket_id=prepared['scope']['ticket_id'], approved=True)
        draft_id = client.resource()['scope']['draft_id']
        rpc('draft_create', 'create', plan=dict(brief='Compare exact local boundary', light='none',
                                              roles={'a': [TEAL]*3, 'b': [TEAL]*3, 'c': [AMBER]*3}))
        rpc('draft_batch', 'shape', expected_revision=0,
            operations=[dict(op='rectangle', rect=[10, 12, 7, 1], color=TEAL, filled=True)])
        rpc('draft_preview', 'shape-view', query=canvas)
        rpc('draft_advance', 'flats', expected_revision=1)
        rpc('draft_batch', 'roles', expected_revision=2, operations=[
            dict(op='region', role=role, runs=[[12, left, right]])
            for role, left, right in [('a', 10, 12), ('b', 13, 14), ('c', 15, 16)]])
        move = dict(op='region_transfer', from_role='a', to_role='b', runs=[[12, 10, 11]])
        moved = rpc('draft_batch', 'same-color', expected_revision=3, operations=[move],
                    query=dict(editable_runs=[[12, 10, 11]]))
        assert moved['comparison_pair'] == dict(from_revision=3, to_revision=4, phase='flats')
        shown = rpc('draft_preview', 'same-color-board', query=dict(canvas, compare_to_revision=3, scale=4))
        assert shown['comparison']['visual_changed_pixels'] == 0
        assert shown['comparison']['region_changed_pixels'] == 2
        assert_transported_panels(tmp_path/'same-color-board.png', (32, 32), (10, 12), 4, TEAL, TEAL)
        assert_transported_panels(tmp_path/'same-color-board.png', (32, 32), (0, 0), 4,
                                  [0, 0, 0, 0], [0, 0, 0, 0], owners=False)
        saved = copy.deepcopy(ports['graphics_drafts'].load(draft_id))
        visible = dict(move, to_role='c', runs=[[12, 12, 12]])
        denied = rpc('draft_batch', 'local-escape', ok=False, expected_revision=4, operations=[visible],
                     query=dict(editable_runs=[[12, 10, 11]]))
        assert denied['details']['reason'] == 'local_edit_escaped'
        assert denied['details']['current_revision'] == 4 and denied['details']['draft_unchanged']
        assert ports['graphics_drafts'].load(draft_id) == saved
        assert rpc('draft_preview', 'same-color-board', query=dict(canvas, compare_to_revision=3, scale=4)) == shown
        rpc('draft_batch', 'visible-recovery', expected_revision=4, operations=[visible],
            query=dict(editable_runs=[[12, 12, 12]]))
        visible_board = rpc('draft_preview', 'visible-board', query=dict(canvas, compare_to_revision=4))
        assert visible_board['comparison']['visual_changed_runs'] == [[12, 12, 12]]
        assert visible_board['comparison']['region_changed_runs'] == [[12, 12, 12]]
        assert_transported_panels(tmp_path/'visible-board.png', (32, 32), (12, 12), 1, TEAL, AMBER)
        assert rpc('draft_preview', 'old-pair', ok=False, query=dict(canvas, compare_to_revision=3))['kind'] == 'stale_plan'
        assert rpc('draft_reject', 'reject')['status'] == 'rejected'
        assert not ports['graphics_store'].load(identity['document_id'])['dirty']
        assert 'comparison_base' not in ports['graphics_drafts'].load(draft_id)
    finally:
        client.close()


def test_public_source_mcp_native32_comparison_and_guarded_recovery(tmp_path):
    run_stdio_comparison(tmp_path)


@pytest.mark.needs_live
def test_public_packaged_mcp_native32_comparison_and_guarded_recovery(tmp_path):
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    run_stdio_comparison(tmp_path, executable)


@pytest.mark.needs_live
def test_packaged_native_comparison_guard_consent_and_one_undo(tmp_path):
    """Actual editor consent and apply; boards remain presentation, not extra layers."""
    from tests.py.integration.test_graphics_stdio import Stdio
    from tests.py.integration.test_graphics_turn import actions
    from tests.py.live.test_graphics_ai_native import wait_json
    from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    def interact(project, state):
        client = Stdio(project, state/'rebuild_state', tmp_path/'mcp.log', executable)
        try:
            client.rpc('initialize', clientInfo=dict(name='Native guarded comparison fixture', version='1'))
            resource = client.resource()
            assert resource['consent'] == 'not_requested' and 'scope' not in resource
            (project/'mcp_client.json').write_text(json.dumps(dict(connection_id=resource['connection_id'])), encoding='utf-8')
            identity = wait_json(project/'native-approved.json')['identity']
            scope = client.resource()['scope']; extra_revision = 0
            def rpc(command, request, ok=True, **arguments):
                response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                    identity=identity, draft_id=scope['draft_id'], request_id=request, **arguments))
                value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
                assert value['ok'] == ok, value
                if command == 'draft_preview' and ok:
                    images = [part for part in response['content'] if part['type'] == 'image']
                    assert len(images) == 1
                    (tmp_path/'comparison-native.png').write_bytes(b64decode(images[0]['data'], validate=True))
                return value['result'] if ok else value
            for command in actions(identity):
                args = copy.deepcopy(command); tool = args.pop('action')
                if tool == 'graphics_ai':
                    args['draft_id'] = scope['draft_id']
                    if 'expected_revision' in args:
                        args['expected_revision'] += scope['context']['revision']+extra_revision
                    if args['command'] == 'draft_create':
                        args['plan']['roles']['accent'] = [[240, 150, 30, 255]]*3
                        args['plan']['edit'] = dict(editable_runs=[[1, 1, 2], [2, 1, 2]], feedback='Preserve red manual source.')
                    if args['command'] == 'draft_batch' and args['operations'][0]['op'] == 'region':
                        args['operations'] = [dict(op='region', role='body', runs=[[1, 1, 2], [2, 1, 1]]),
                                              dict(op='region', role='accent', runs=[[2, 2, 2]])]
                response = client.rpc('tools/call', name=tool, arguments=args)
                assert not response.get('isError'), response
                if args.get('command') == 'draft_batch' and args['operations'][0]['op'] == 'region':
                    before = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))['result']
                    move = dict(op='region_transfer', from_role='body', to_role='accent', runs=[[1, 2, 2]])
                    denied = rpc('draft_batch', 'native-local-escape', ok=False, expected_revision=before['revision'],
                                 operations=[move], query=dict(editable_runs=[[1, 1, 1]]))
                    assert denied['details']['reason'] == 'local_edit_escaped' and denied['details']['draft_unchanged']
                    assert denied['details']['current_revision'] == before['revision']
                    moved = rpc('draft_batch', 'native-local-recovery', expected_revision=before['revision'],
                                operations=[move], query=dict(editable_runs=[[1, 2, 2]]))
                    assert moved['last_effect']['local_edit']['editable_pixels'] == 1
                    query = dict(x=0, y=0, width=4, height=4, scale=4, compare_to_revision=before['revision'])
                    board = rpc('draft_preview', 'native-aligned-board', query=query)
                    assert board['image_layout'] == 'comparison_2x2'
                    assert board['comparison']['visual_changed_runs'] == [[1, 2, 2]]
                    assert board['comparison']['region_changed_runs'] == [[1, 2, 2]]
                    assert_transported_panels(tmp_path/'comparison-native.png', (4, 4), (2, 1), 4,
                                              [20, 60, 200, 255], [240, 150, 30, 255])
                    assert_transported_panels(tmp_path/'comparison-native.png', (4, 4), (0, 0), 4,
                                              [255, 0, 0, 255], [255, 0, 0, 255], owners=False)
                    (tmp_path/'comparison-native.json').write_text(json.dumps(board['comparison']), encoding='utf-8')
                    extra_revision += 1
                if args.get('command') == 'draft_offer':
                    receipt = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))['result']
                    assert receipt['applied'] and receipt['edit']['protected_pixels_unchanged']
            assert client.resource()['consent'] == 'applied'
            (project/'mcp_done.json').write_text('{}', encoding='utf-8')
            evidence = wait_json(project/'native-verified.json')
            assert evidence['one_undo'] and evidence['manual_preserved'] and evidence['native_consent']
        finally:
            client.close()
    run_native_roundtrip(tmp_path, 'ai_roundtrip', 'GRAPHICS_AI_NATIVE_STDIO_OK',
                         scenario_directory='graphics', editor_plugin=True, interaction=interact)


@pytest.mark.parametrize('pixel_prefix', [False, True])
def test_svg_refusal_preserves_pixel_draft_receipts_and_restart(tmp_path, pixel_prefix):
    from tests.py.integration.test_graphics_ai import PLAN
    with drawing(tmp_path) as (agent, ports, identity):
        call(agent, identity, 'draft_create', 'pixel-create', plan=PLAN)
        saved = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        source = '<svg viewBox="0 0 4 4"><rect data-role="body" fill="#143cc8" x="1" y="1" width="2" height="2"/></svg>'
        operations = [dict(op='svg', source=source)]
        pixel = dict(op='paint', points=[[1, 1]], size=1, color=[20, 60, 200, 255])
        if pixel_prefix: operations.insert(0, pixel)
        error = call(agent, identity, 'draft_batch', 'unsupported-svg', expected_revision=0,
                     operations=operations, ok=False)
        assert error['kind'] == 'invalid_input' and source not in json.dumps(error)
        assert ports['graphics_drafts'].load('draft_test') == saved
        assert ports['graphics_store'].load(identity['document_id']) == working
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        read = call(resumed, identity, 'draft_read', 'after-restart')
        assert read['revision'] == 0 and 'svg' not in read
        recovered = call(resumed, identity, 'draft_batch', 'pixel-recovery', expected_revision=0, operations=[pixel])
        assert recovered['revision'] == 1 and recovered['opaque_pixels'] == 1
        assert 'unsupported-svg' not in ports['graphics_drafts'].load('draft_test')['receipts']
        assert ports['graphics_store'].load(identity['document_id']) == working
