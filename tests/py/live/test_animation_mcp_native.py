"""Installed MCP stdio -> explicit native animation consent -> one history edit."""
import json
import os
from base64 import b64decode
from functools import partial

import pytest

from python.formats.png import decode
from tests.py.integration.test_graphics_stdio import Stdio
from tests.py.live.test_graphics_ai_native import wait_json
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


URI = 'godot-agent://graphics-animation/connection'
FEEDBACK = dict(works='Decoded both exact frame images', friction='No errors in the fixture',
                limitations='Synthetic pixels and no provider')


def exchange(project, state, *, client):
    def resource():
        result = client.rpc('resources/read', uri=URI)
        return json.loads(result['contents'][0]['text'])

    def ack(name):
        (project / (name + '.json')).write_text('{}', encoding='utf-8')

    def command(name, request_id, *, ok=True, **extra):
        reply = client.rpc('tools/call', name='graphics_animation_ai',
                           arguments=dict(command=name, request_id=request_id, **scope_args, **extra))
        result = json.loads(reply['content'][0]['text'])
        assert result['ok'] is ok and reply['isError'] is (not ok), result
        return result['result'] if ok else result, reply['content'][1:]

    prepared = wait_json(project/'native-prepared.json')
    identity = prepared['identity']
    private = resource()
    assert private['consent'] == 'prepared' and 'scope' not in private
    scope_args = dict(identity=identity, draft_id='unapproved')
    assert command('draft_read', 'before', ok=False)[0]['kind'] == 'unavailable'
    ack('mcp-prepared-checked')
    wait_json(project/'native-approved.json')
    approved = resource()
    assert approved['consent'] == 'approved' and approved['remaining_commands'] == 32
    scope = approved['scope']
    context = scope['context']
    assert context['identity'] == identity
    assert (context['revision'], context['width'], context['height']) == (1, 32, 32)
    assert 0 < approved['remaining_seconds'] <= 300
    scope_args['draft_id'] = scope['draft_id']
    assert command('draft_create', 'create', plan=dict(loop=True, frames=[
        dict(id='frame_1', name='First', duration_ms=90),
        dict(id='frame_2', name='Second', duration_ms=170),
    ]))[0]['revision'] == 1
    assert command('draft_batch', 'draw', expected_revision=1, operations=[
        dict(op='frame_edit', frame='frame_2', operations=[
            dict(op='runs', layer='layer_1', runs=[[2, 3, 3]], color=[20, 60, 200, 255])
        ])
    ])[0]['revision'] == 2
    for number, point, color in ((1, (0, 0), bytes([255, 0, 0, 255])),
                                  (2, (3, 2), bytes([20, 60, 200, 255]))):
        frame = f'frame_{number}'
        result, (image,) = command('draft_preview', f'inspect-{number}',
                                   query=dict(view='frame', frame=frame, scale=1))
        assert result['inspected_frames'] == [frame] and image['mimeType'] == 'image/png'
        width, height, raw = decode(b64decode(image['data'], validate=True))
        x, y = point
        offset = (y * 32 + x) * 4
        assert (width, height) == (32, 32)
        assert raw == bytes(offset) + color + bytes(32 * 32 * 4 - offset - 4)
    offer, _ = command('draft_offer', 'apply', expected_revision=2, feedback=FEEDBACK)
    assert offer['status'] == 'accepted' and offer['working_revision'] == 2
    assert resource()['consent'] == 'applied'
    ack('mcp-offered')
    observed = wait_json(project/'native-observed.json')
    assert observed['client_revision'] == 2 and observed['document_revision'] == 2, observed
    assert observed['frames'] == 2 and not observed['working'] and not observed['busy'], observed
    ack('mcp-observed-checked')
    wait_json(project/'native-revoked.json')
    revoked = resource()
    assert revoked['consent'] == 'revoked' and 'scope' not in revoked
    assert command('draft_read', 'after', ok=False)[0]['kind'] == 'unavailable'
    assert not (project/'art').exists()
    ack('mcp-revoke-checked')


@pytest.mark.needs_live
def test_installed_animation_mcp_consent_apply_refresh_undo_redo_and_revoke(tmp_path):
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable or not os.environ.get('GODOT_AGENT_GODOT_BIN'):
        pytest.skip('explicit installed EXE and Godot required')
    project = tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    # Warm the packaged process before the native consent rendezvous starts.
    client = Stdio(project, tmp_path/'state/rebuild_state', tmp_path/'mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Packaged animation acceptance', version='1'))
        info = client.rpc('resources/read', uri=URI)
        initial = json.loads(info['contents'][0]['text'])
        assert initial['consent'] == 'not_requested' and 'scope' not in initial
        run_native_roundtrip(tmp_path, 'animation_mcp_roundtrip', 'ANIMATION_PACKAGED_NATIVE_MCP_OK',
                             scenario_directory='graphics', editor_plugin=True,
                             interaction=partial(exchange, client=client))
    finally:
        client.close()
    output = (tmp_path/'godot.log').read_text('utf-8')
    assert 'ERROR:' not in output, output
