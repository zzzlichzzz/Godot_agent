"""Preserve and replay one independent 32x32 artist result through packaged MCP."""
import json
import os
import shutil
from base64 import b64decode
from pathlib import Path

import pytest

from python.formats.png import decode
from tests.py.integration.test_graphics_stdio import Stdio
from tests.py.live.test_graphics_ai_native import wait_json
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


URI = 'godot-agent://graphics-animation/connection'
FEEDBACK = dict(
    works='Automated replay decoded each returned 32x32 RGBA preview and compared every byte with the preserved artist source.',
    friction='The replay adapter must clear inherited source pixels and respect the preview edge limit.',
    limitations='This automated transport replay is not an artist interaction or visual approval; independent inspection is preserved separately.',
)


def _rgba(frame, palette):
    return b''.join(bytes(palette[symbol]) for row in frame['rows'] for symbol in row)


def _validate(attempt):
    assert attempt['loop'] is True
    palette = attempt['palette']
    assert 1 <= len(palette) <= 32 and palette['.'] == [0, 0, 0, 0]
    assert all(len(color) == 4 and all(type(channel) is int and 0 <= channel <= 255 for channel in color)
               for color in palette.values())
    frames = attempt['frames']
    assert 3 <= len(frames) <= 5 and frames[0]['id'] == 'frame_1'
    assert len({frame['id'] for frame in frames}) == len(frames)
    for frame in frames:
        assert 20 <= frame['duration_ms'] <= 2000
        assert len(frame['rows']) == 32
        assert all(len(row) == 32 and set(row) <= set(palette) for row in frame['rows'])


def _frame_operations(attempt):
    result = []
    for frame in attempt['frames']:
        runs_by_color = {}
        for y, row in enumerate(frame['rows']):
            x = 0
            while x < 32:
                symbol = row[x]
                end = x + 1
                while end < 32 and row[end] == symbol:
                    end += 1
                if symbol != '.':
                    runs_by_color.setdefault(symbol, []).append([y, x, end - 1])
                x = end
        edits = [dict(op='clear', layer='layer_1', rect=[0, 0, 32, 32])]
        edits.extend(dict(op='runs', layer='layer_1', runs=runs, color=attempt['palette'][symbol])
                     for symbol, runs in sorted(runs_by_color.items()))
        result.append(dict(op='frame_edit', frame=frame['id'], operations=edits))
    return result


def _append_transcript(path, method, params, result):
    with path.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(dict(method=method, params=params, result=result), ensure_ascii=False) + '\n')


def _exchange(project, state, *, client, attempt, evidence):
    transcript = evidence / 'mcp-transcript.jsonl'

    def rpc(method, **params):
        result = client.rpc(method, **params)
        _append_transcript(transcript, method, params, result)
        return result

    def resource():
        result = rpc('resources/read', uri=URI)
        return json.loads(result['contents'][0]['text'])

    def ack(name):
        (project / (name + '.json')).write_text('{}', encoding='utf-8')

    def command(name, request_id, *, ok=True, **extra):
        args = dict(command=name, request_id=request_id, **scope_args, **extra)
        reply = rpc('tools/call', name='graphics_animation_ai', arguments=args)
        result = json.loads(reply['content'][0]['text'])
        assert result['ok'] is ok and reply['isError'] is (not ok), result
        return result['result'] if ok else result, reply['content'][1:]

    prepared = wait_json(project / 'native-prepared.json')
    identity = prepared['identity']
    private = resource()
    assert private['consent'] == 'prepared' and 'scope' not in private
    scope_args = dict(identity=identity, draft_id='not-yet-approved')
    assert command('draft_read', 'before', ok=False)[0]['kind'] == 'unavailable'
    ack('mcp-prepared-checked')
    wait_json(project / 'native-approved.json')
    approved = resource()
    assert approved['consent'] == 'approved' and approved['remaining_commands'] == 32
    scope = approved['scope']
    context = scope['context']
    assert context['identity'] == identity
    assert (context['revision'], context['width'], context['height']) == (1, 32, 32)
    assert 0 < approved['remaining_seconds'] <= 300
    scope_args['draft_id'] = scope['draft_id']

    created, _ = command('draft_create', 'artist-create', plan=dict(loop=attempt['loop'], frames=[
        {key: frame[key] for key in ('id', 'name', 'duration_ms')} for frame in attempt['frames']
    ]))
    assert created['revision'] == 1
    drawn, _ = command('draft_batch', 'artist-pixels', expected_revision=1,
                       operations=_frame_operations(attempt))
    assert drawn['revision'] == 2

    expected_frames = {frame['id']: _rgba(frame, attempt['palette']) for frame in attempt['frames']}
    for frame in attempt['frames']:
        result, (image,) = command('draft_preview', 'inspect-' + frame['id'],
                                   query=dict(view='frame', frame=frame['id'], scale=1))
        assert result['inspected_frames'] == [frame['id']] and image['mimeType'] == 'image/png'
        width, height, raw = decode(b64decode(image['data'], validate=True))
        assert (width, height) == (32, 32) and raw == expected_frames[frame['id']]
        (evidence / 'previews').mkdir(exist_ok=True)
        (evidence / 'previews' / (frame['id'] + '.png')).write_bytes(b64decode(image['data'], validate=True))

    sheet_result, (sheet_image,) = command('draft_preview', 'inspect-contact-sheet',
                                          query=dict(view='sheet', scale=2))
    assert set(sheet_result['inspected_frames']) == set(expected_frames)
    sheet_width, sheet_height, sheet = decode(b64decode(sheet_image['data'], validate=True))
    columns = min(4, len(attempt['frames']))
    base_width, base_height = columns * 32, ((len(attempt['frames']) + columns - 1) // columns) * 32
    assert (sheet_width, sheet_height) == (base_width * 2, base_height * 2)
    expected_sheet = bytearray(base_width * base_height * 4)
    for index, frame in enumerate(attempt['frames']):
        raw = expected_frames[frame['id']]
        tile_x, tile_y = index % 4 * 32, index // 4 * 32
        for y in range(32):
            start = ((tile_y + y) * base_width + tile_x) * 4
            expected_sheet[start:start + 32 * 4] = raw[y * 32 * 4:(y + 1) * 32 * 4]
    expected_scaled = b''.join(
        b''.join(expected_sheet[(y * base_width + x) * 4:(y * base_width + x + 1) * 4] * 2
                 for x in range(base_width)) * 2
        for y in range(base_height)
    )
    assert sheet == expected_scaled
    (evidence / 'previews' / 'contact-sheet.png').write_bytes(b64decode(sheet_image['data'], validate=True))

    offer, _ = command('draft_offer', 'artist-offer', expected_revision=2, feedback=FEEDBACK)
    assert offer['status'] == 'accepted' and offer['working_revision'] == 2
    assert resource()['consent'] == 'applied'
    ack('mcp-offered')
    observed = wait_json(project / 'native-observed.json')
    assert observed['client_revision'] == 2 and observed['document_revision'] == 2, observed
    assert observed['frames'] == len(attempt['frames']) and not observed['working'] and not observed['busy'], observed
    ack('mcp-observed-checked')
    wait_json(project / 'native-revoked.json')
    revoked = resource()
    assert revoked['consent'] == 'revoked' and 'scope' not in revoked
    assert command('draft_read', 'after-revoke', ok=False)[0]['kind'] == 'unavailable'
    assert not (project / 'art').exists()
    ack('mcp-revoke-checked')


@pytest.mark.needs_live
def test_installed_original_reference_artist_trial(tmp_path):
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    attempt_path = os.environ.get('GODOT_AGENT_ANIMATION_TRIAL_JSON')
    evidence_path = os.environ.get('GODOT_AGENT_ANIMATION_TRIAL_EVIDENCE')
    if not executable or not godot or not attempt_path or not evidence_path:
        pytest.skip('explicit installed EXE, Godot and preserved artist trial required')
    attempt_file = Path(attempt_path)
    evidence = Path(evidence_path)
    assert attempt_file.is_file() and not evidence.exists(), 'Use a new evidence directory; never overwrite a trial run.'
    attempt = json.loads(attempt_file.read_text('utf-8'))
    _validate(attempt)
    evidence.mkdir(parents=True)
    (evidence / 'attempt-source.json').write_text(json.dumps(attempt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    project = tmp_path / 'project'
    project.mkdir()
    (project / 'project.godot').write_text('config_version=5\n', encoding='utf-8')
    (project / 'artist-attempt.json').write_text(json.dumps(attempt, ensure_ascii=False), encoding='utf-8')
    client = Stdio(project, tmp_path / 'state/rebuild_state', tmp_path / 'mcp.log', executable)
    try:
        initialize = client.rpc('initialize', clientInfo=dict(name='Independent Sonic artist trial', version='1'))
        _append_transcript(evidence / 'mcp-transcript.jsonl', 'initialize',
                           dict(clientInfo=dict(name='Independent Sonic artist trial', version='1')), initialize)
        initial = client.rpc('resources/read', uri=URI)
        _append_transcript(evidence / 'mcp-transcript.jsonl', 'resources/read', dict(uri=URI), initial)
        resource = json.loads(initial['contents'][0]['text'])
        assert resource['consent'] == 'not_requested' and 'scope' not in resource
        run_native_roundtrip(tmp_path, 'animation_artist_trial_roundtrip', 'ANIMATION_ARTIST_TRIAL_OK',
                             scenario_directory='graphics', editor_plugin=True,
                             interaction=lambda project, state: _exchange(
                                 project, state, client=client, attempt=attempt, evidence=evidence))
    finally:
        client.close()

    output = (tmp_path / 'godot.log').read_text('utf-8')
    assert 'ERROR:' not in output, output
    native_screenshot = tmp_path / 'native-roundtrip.png'
    (evidence / 'native-playback.png').write_bytes(native_screenshot.read_bytes())
    trace = wait_json(project / 'native-playback.json')
    assert trace['visited'] == list(range(len(attempt['frames'])))
    assert trace['loop'] is True
    (evidence / 'native-playback.json').write_text(json.dumps(trace, indent=2) + '\n', encoding='utf-8')
    playback_frames = evidence / 'native-playback-frames'
    playback_frames.mkdir()
    for index in range(len(attempt['frames'])):
        captured = project / ('native-playback-frame-%02d.png' % index)
        assert captured.is_file(), 'Native playback did not capture frame %d' % index
        shutil.copy2(captured, playback_frames / ('frame_%d.png' % (index + 1)))
    (evidence / 'native-confirmation.log').write_text(output, encoding='utf-8')
