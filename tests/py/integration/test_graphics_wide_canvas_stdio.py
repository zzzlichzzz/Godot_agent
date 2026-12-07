"""One reusable source/package MCP lifecycle; no installed/native acceptance claim."""
import copy
import json
from base64 import b64decode
from pathlib import Path
from python.formats.png import decode
from python.runtime.bootstrap import build_agent, default_ports
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_graphics_stdio import Stdio
from tests.py.integration.test_graphics_wide_canvas import PLAN, LEFT, RIGHT, BLUE, RED, rgba


def run_stdio_wide_canvas(tmp_path, executable=None):
    """Parent may run the identical oracle with an explicit packaged executable."""
    project = tmp_path/'project'; project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'cli', state_dir=str(tmp_path/'state'))
    agent = build_agent(str(project), 'cli', ports=ports)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='Native 128 by 64 synthetic fixture', width=128, height=64)['identity']
    invoke(agent, ports, action='batch', identity=identity, expected_revision=0, request_id='source',
           operations=[dict(op='paint', layer='layer_1', points=[[127, 63]], color=RED, size=1)])
    working_path = Path(ports['graphics_store']._path(identity['document_id']))
    original = working_path.read_bytes(); original_document = copy.deepcopy(ports['graphics_store'].load(identity['document_id'])['session']['document'])
    client = Stdio(project, tmp_path/'state', tmp_path/'mcp.log', executable)
    connection = None; draft_id = 'unapproved'; calls = []; image_sizes = []; text_sizes = []
    try:
        client.rpc('initialize', clientInfo=dict(name='Bounded rectangular canvas acceptance', version='1'))
        assert {'graphics_skill', 'graphics_ai'} <= {row['name'] for row in client.rpc('tools/list')['tools']}
        resource = client.resource(); connection = resource['connection_id']
        assert resource['consent'] == 'not_requested' and 'scope' not in resource
        def rpc(command, request, ok=True, **arguments):
            calls.append(request)
            response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                identity=identity, draft_id=draft_id, request_id=request, **arguments))
            text = next(part['text'] for part in response['content'] if part['type'] == 'text')
            text_sizes.append(len(text.encode('utf-8')))
            value = json.loads(text)
            assert value['ok'] == ok and bool(response.get('isError')) == (not ok), value
            images = [part for part in response['content'] if part['type'] == 'image']
            if ok and command == 'draft_preview':
                assert len(images) == 1 and images[0]['mimeType'] == 'image/png'
                image_sizes.append(len(images[0]['data']))
                value['result']['png_b64'] = images[0]['data']
            else: assert not images
            return value['result'] if ok else value
        assert rpc('draft_create', 'unapproved', ok=False, plan=PLAN)['kind'] == 'unavailable'
        assert working_path.read_bytes() == original and not ports['graphics_drafts'].ids()
        prepared = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=1,
                          request_id='prepare', connection_id=connection)
        invoke(agent, ports, action='mcp_decision', identity=identity, connection_id=connection,
               ticket_id=prepared['scope']['ticket_id'], approved=True)
        approved = client.resource(); draft_id = approved['scope']['draft_id']
        assert approved['consent'] == 'approved' and approved['remaining_commands'] == 32
        context = approved['scope']['context']
        assert (context['width'], context['height'], context['revision']) == (128, 64, 1)
        grant = ports['graphics_links'].load(connection)['grant']
        assert grant['expires_at']-grant['approved_at'] == 300
        draft_path = Path(ports['graphics_drafts']._path(draft_id))
        def draft(): return ports['graphics_drafts'].load(draft_id)
        edit = dict(editable_runs=[[0, 0, 0], [63, 126, 126]], feedback='Synthetic two-cell correction; preserve original pixels.')
        created = rpc('draft_create', 'create', plan=dict(copy.deepcopy(PLAN), edit=edit))
        shaped = rpc('draft_batch', 'shape', expected_revision=created['revision'], operations=[
            dict(op='paint', points=[[0, 0]], color=BLUE, size=1),
            dict(op='paint', points=[[126, 63]], color=BLUE, size=1)])
        left = rpc('draft_preview', 'left', query=dict(LEFT, view='canvas', scale=2, background='checkerboard'))
        assert decode(b64decode(left['png_b64']))[:2] == (256, 128)
        assert rgba(left) == bytes(BLUE)+bytes(4095*4) and len(draft()['seen']) == 4096
        before = draft_path.read_bytes()
        assert rpc('draft_advance', 'partial', ok=False, expected_revision=shaped['revision'])['kind'] == 'denied'
        assert rpc('draft_preview', 'over-wide', ok=False, query=dict(LEFT, width=65))['kind'] == 'invalid_input'
        assert draft_path.read_bytes() == before
        right = rpc('draft_preview', 'right', query=dict(RIGHT, compare_to_revision=created['revision']))
        assert decode(b64decode(right['png_b64']))[:2] == (128, 128)
        assert rgba(right) == bytes(4094*4)+bytes(BLUE)+bytes(RED)
        assert right['comparison']['visual_changed_pixels'] == 2 and right['comparison']['shown_visual_changed_pixels'] == 1
        assert draft()['seen'] == list(range(8192)) and draft()['seen_revision'] == shaped['revision']
        before = draft_path.read_bytes()
        protected = rpc('draft_batch', 'protected', ok=False, expected_revision=shaped['revision'], operations=[
            dict(op='paint', points=[[127, 0]], color=BLUE, size=1)])
        assert protected['kind'] == 'denied' and protected['details']['reason'] == 'protected_pixels_changed'
        local = rpc('draft_batch', 'local', ok=False, expected_revision=shaped['revision'],
                    query=dict(editable_runs=[[63, 126, 126]]), operations=[dict(op='paint', points=[[0, 0]], color=RED, size=1)])
        assert local['kind'] == 'denied' and local['details']['reason'] == 'local_edit_escaped'
        assert draft_path.read_bytes() == before and working_path.read_bytes() == original
        current = rpc('draft_advance', 'flats', expected_revision=shaped['revision'])
        current = rpc('draft_batch', 'regions', expected_revision=current['revision'],
                      operations=[dict(op='region', role='body', runs=edit['editable_runs'])])
        for phase in ('shading', 'details', 'ready'):
            for name, query in [('left', LEFT), ('right', RIGHT)]:
                view = rpc('draft_preview', 'inspect-before-'+phase+'-'+name, query=query)
                assert view['revision'] == current['revision']
            current = rpc('draft_advance', phase, expected_revision=current['revision'])
            assert current['phase'] == phase
        assert rpc('draft_offer', 'unseen-offer', ok=False, expected_revision=current['revision'])['kind'] == 'denied'
        for name, query in [('left', LEFT), ('right', RIGHT)]:
            view = rpc('draft_preview', 'ready-'+name, query=query)
            assert decode(b64decode(view['png_b64']))[:2] == (64, 64)
            assert view['revision'] == current['revision'] and view['phase'] == 'ready'
        assert draft()['seen_revision'] == current['revision'] and draft()['seen'] == list(range(8192))
        assert rgba(view) == bytes(4094*4)+bytes(BLUE)+bytes(RED)
        read = rpc('draft_read', 'masks', query=dict(include_region_runs=True))
        assert read['region_runs'] == {'body': edit['editable_runs']} and read['region_runs_revision'] == current['revision']
        assert read['edit']['editable_pixels'] == 2 and read['edit']['protected_pixels'] == 8190
        assert rpc('draft_reject', 'reject')['status'] == 'rejected'
        before = draft_path.read_bytes()
        assert rpc('draft_read', 'terminal', ok=False)['kind'] == 'conflict'
        assert draft_path.read_bytes() == before and working_path.read_bytes() == original
        assert draft()['workflow']['document']['layers'][0] == original_document['layers'][0]
        row = ports['graphics_links'].load(connection)
        assert len(row['grant']['calls']) == len(calls)-1 <= 32
        assert client.resource()['remaining_commands'] == 32-len(row['grant']['calls'])
        proof = dict(graphics_calls=len(calls), approved_calls=len(row['grant']['calls']), native_size=[128, 64],
                     inspected_positions=len(draft()['seen']), max_text_bytes=max(text_sizes), max_png_b64_bytes=max(image_sizes),
                     original_working_unchanged=True, native_approval_tested=False, installed_tested=False)
        (tmp_path/'wide-canvas-proof.json').write_text(json.dumps(proof, indent=2)+'\n', encoding='utf-8')
    finally:
        client.close()
    assert client.process.returncode == 0 and not client.reader.is_alive()
    assert connection is not None and not ports['graphics_links'].live(connection)
    assert ports['graphics_links'].load(connection)['status'] == 'closed'
    assert working_path.read_bytes() == original
    assert sorted(p.name for p in project.iterdir()) == ['project.godot']
    return proof


def test_source_mcp_wide_lifecycle_two_tiles_masks_budget_refusal_and_exact_close(tmp_path):
    run_stdio_wide_canvas(tmp_path)
