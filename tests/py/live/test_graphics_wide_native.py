"""Packaged MCP and actual native dialogs/history on an isolated 128x64 canvas."""
import json
import os
from base64 import b64decode
from hashlib import sha256
from pathlib import Path

import pytest
from python.formats.png import decode
from tests.py.integration.test_graphics_stdio import Stdio
from tests.py.live.test_graphics_ai_native import wait_json
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip

SCHEDULE = (
    ('draft_create', 'wide-create', True),
    ('draft_batch', 'wide-shape', True),
    ('draft_preview', 'wide-silhouette-left', True),
    ('draft_advance', 'wide-incomplete', False),
    ('draft_preview', 'wide-compare-too-large', False),
    ('draft_preview', 'wide-silhouette-right', True),
    ('draft_advance', 'wide-flats', True),
    ('draft_batch', 'wide-region', True),
    ('draft_read', 'wide-masks', True),
    ('draft_preview', 'wide-flats-left', True),
    ('draft_preview', 'wide-flats-right', True),
    ('draft_advance', 'wide-shading', True),
    ('draft_preview', 'wide-shading-left', True),
    ('draft_preview', 'wide-shading-right', True),
    ('draft_advance', 'wide-details', True),
    ('draft_preview', 'wide-details-left', True),
    ('draft_preview', 'wide-details-right', True),
    ('draft_advance', 'wide-ready', True),
    ('draft_preview', 'wide-ready-left', True),
    ('draft_preview', 'wide-ready-right', True),
    ('draft_offer', 'wide-offer', True),
)
RUNS = [[30, 62, 65], [31, 62, 65]]
AREA = {y*128+x for y, x0, x1 in RUNS for x in range(x0, x1+1)}
BLUE = [20, 60, 200, 255]
FEEDBACK = 'Preserve both manual corner pixels; add only the bounded generic patch.'


def pixels(color=None, *, manual=True):
    result = bytearray(128*64*4)
    if manual:
        result[:4] = bytes([255, 0, 0, 255])
        result[-4:] = bytes([60, 180, 80, 255])
    if color is not None:
        for at in AREA:
            result[at*4:at*4+4] = bytes(color)
    return bytes(result)


def checkpoint(path):
    envelope = json.loads(path.read_text('utf-8'))
    canonical = json.dumps(envelope['payload'], ensure_ascii=False, sort_keys=True,
                           separators=(',', ':'), allow_nan=False).encode('utf-8')
    assert envelope['sha256'] == sha256(canonical).hexdigest()
    return envelope['payload']


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def indexed(reply, x, rgba):
    assert reply['tile'] == dict(x=x, y=0, width=64, height=64)
    expected_palette, expected_indices, expected_mask = [], [], []
    for y in range(64):
        row, mask = [], []
        for column in range(x, x+64):
            at = y*128+column
            color = list(rgba[at*4:at*4+4])
            if color not in expected_palette:
                expected_palette.append(color)
            row.append(expected_palette.index(color))
            mask.append('1' if at in AREA else '0')
        expected_indices.append(row)
        expected_mask.append(''.join(mask))
    assert reply['palette'] == expected_palette
    assert reply['indices'] == expected_indices
    assert reply['mask'] == expected_mask
    assert sum(row.count('1') for row in reply['mask']) == 4  # Source pixels are not silhouette.


def assert_png(path, rgba, *, scale=1, comparison=False):
    width, height, actual = decode(path.read_bytes())
    assert (width, height) == ((256, 128) if comparison else (128*scale, 64*scale))
    if comparison:
        before, magenta = pixels(), pixels([255, 0, 255, 255], manual=False)
        blank = bytes(128*64*4)
        expected = b''.join(before[y*512:(y+1)*512]+rgba[y*512:(y+1)*512] for y in range(64))
        expected += b''.join(magenta[y*512:(y+1)*512]+blank[y*512:(y+1)*512] for y in range(64))
    else:
        rows = [b''.join(rgba[(y*128+x)*4:(y*128+x+1)*4]*scale for x in range(128)) for y in range(64)]
        expected = b''.join(row*scale for row in rows)
    assert actual == expected


def assert_layers(document, source, *, assigned, phase):
    assert (document['width'], document['height']) == (128, 64)
    assert document['layers'][0] == source['layers'][0]
    assert len(document['layers']) == 6
    for kind, layer in zip(('silhouette', 'flats', 'shadow', 'light', 'details'), document['layers'][1:]):
        assert layer['id'] == 'ai1_'+kind
        assert layer['visible'] is (phase == 'silhouette' if kind == 'silhouette' else True)
        filled = kind == 'silhouette' or (kind == 'flats' and assigned)
        assert b64decode(layer['pixels'], validate=True) == pixels(BLUE if filled else None, manual=False)


@pytest.mark.needs_live
def test_packaged_wide_native_consent_coverage_png_and_one_undo_redo(tmp_path):
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not executable or not godot:
        pytest.skip('explicit packaged candidate and Godot required; a skip is not acceptance')
    assert Path(executable).is_file() and Path(godot).is_file()

    def interact(project, state):
        client = Stdio(project, state/'rebuild_state', tmp_path/'mcp.log', executable)
        calls, resources = [], []

        def resource():
            value = client.resource()
            resources.append(value)
            return value

        try:
            client.rpc('initialize', clientInfo=dict(name='Wide native acceptance', version='1'))
            first = resource()
            assert first['consent'] == 'not_requested' and 'scope' not in first
            write_json(project/'mcp_client.json', dict(connection_id=first['connection_id']))
            assert wait_json(project/'native-prepared.json') == dict(connection_id=first['connection_id'], width=128, height=64)
            prepared = resource()
            assert prepared['consent'] == 'prepared' and 'scope' not in prepared
            write_json(project/'mcp_prepared_checked.json', {})
            identity = wait_json(project/'native-approved.json')['identity']
            approved = resource()
            assert approved['consent'] == 'approved' and approved['remaining_commands'] == 32
            scope, context = approved['scope'], approved['scope']['context']
            assert context['identity'] == identity
            assert (context['width'], context['height'], context['revision']) == (128, 64, 2)
            discovery = client.rpc('tools/call', name='graphics_skill', arguments=dict(command='discover'))
            guide = json.loads(next(part['text'] for part in discovery['content'] if part['type'] == 'text'))
            assert guide['ok'] and not discovery.get('isError')
            assert guide['result']['version'] == '1.10.0'
            assert guide['result']['limits'] == dict(canvas=64, tile=32, commands=32, seconds=300,
                                                   canvas_width=128, canvas_height=64, wide_tile=64)
            root = state/'rebuild_state'/'cli'/'graphics'/identity['project_id']
            working_path = root/(identity['document_id']+'.json')
            draft_path = root/'drafts'/(scope['draft_id']+'.json')
            link_path = root/'mcp'/(first['connection_id']+'.json')
            grant = checkpoint(link_path)['grant']
            assert grant['status'] == 'approved' and grant['scope'] == scope and grant['calls'] == {}
            assert grant['expires_at']-grant['approved_at'] == 300
            source_checkpoint = checkpoint(working_path)
            source_session = source_checkpoint['session']
            source = source_session['document']
            assert source['revision'] == 2 and len(source['layers']) == 1
            assert (source['width'], source['height']) == (128, 64)
            assert b64decode(source['layers'][0]['pixels'], validate=True) == pixels()
            assert len(source_session['undo']) == 2 and source_session['redo'] == []
            working = working_path.read_bytes()
            write_json(tmp_path/'wide-source-checkpoint.json', source_checkpoint)

            def rpc(command, request, ok=True, **arguments):
                assert (command, request, ok) == SCHEDULE[len(calls)]
                response = client.rpc('tools/call', name='graphics_ai', arguments=dict(command=command,
                    identity=identity, draft_id=scope['draft_id'], request_id=request, **arguments))
                value = json.loads(next(part['text'] for part in response['content'] if part['type'] == 'text'))
                assert value['ok'] is ok and bool(response.get('isError')) is (not ok), value
                calls.append((command, request, ok))
                write_json(tmp_path/(request+'.json'), value)
                images = [part for part in response['content'] if part['type'] == 'image']
                if command == 'draft_preview' and ok:
                    assert len(images) == 1 and images[0]['mimeType'] == 'image/png'
                    (tmp_path/(request+'.png')).write_bytes(b64decode(images[0]['data'], validate=True))
                else:
                    assert images == []
                if command != 'draft_offer':
                    assert working_path.read_bytes() == working, 'Private/denied calls mutated source working state'
                return value['result'] if ok else value

            plan = dict(brief='Bounded generic shape spanning one tile boundary', light='none',
                        roles=dict(patch=[BLUE, BLUE, BLUE]), edit=dict(editable_runs=RUNS, feedback=FEEDBACK))
            created = rpc('draft_create', 'wide-create', plan=plan)
            assert (created['phase'], created['revision'], created['opaque_pixels']) == ('silhouette', 2, 0)
            assert created['regions'] == {} and created['bounds'] is None
            assert created['edit']['baseline_rgba_sha256'] == sha256(pixels()).hexdigest()
            shape = rpc('draft_batch', 'wide-shape', expected_revision=created['revision'],
                        operations=[dict(op='rectangle', rect=[62, 30, 4, 2], color=BLUE, filled=True)])
            assert (shape['phase'], shape['revision'], shape['opaque_pixels']) == ('silhouette', 3, 8)
            assert shape['bounds'] == [62, 30, 66, 32] and shape['uncovered_pixels'] == 8
            assert shape['comparison_pair'] == dict(from_revision=2, to_revision=3, phase='silhouette')
            query = dict(x=0, y=0, width=64, height=64, view='canvas')
            left = rpc('draft_preview', 'wide-silhouette-left', query=query)
            indexed(left, 0, pixels(BLUE))
            assert_png(tmp_path/'wide-silhouette-left.png', pixels(BLUE))
            saved = draft_path.read_bytes()
            inspected = checkpoint(draft_path)
            assert inspected['seen_revision'] == 3
            assert inspected['seen'] == [y*128+x for y in range(64) for x in range(64)]
            denied = rpc('draft_advance', 'wide-incomplete', ok=False, expected_revision=3)
            assert denied['kind'] == 'denied'
            assert denied['message'] == 'Inspect all current-revision tiles with draft_preview before advancing/applying.'
            assert draft_path.read_bytes() == saved
            assert resource()['remaining_commands'] == 28  # A refusal consumes exactly one command.
            denied = rpc('draft_preview', 'wide-compare-too-large', ok=False,
                         query=dict(query, scale=2, compare_to_revision=2))
            assert denied['kind'] == 'invalid_input' and denied['message'] == 'Scaled preview edge exceeds 256 pixels.'
            assert draft_path.read_bytes() == saved
            assert resource()['remaining_commands'] == 27
            board = rpc('draft_preview', 'wide-silhouette-right',
                        query=dict(query, x=64, scale=1, compare_to_revision=2))
            indexed(board, 64, pixels(BLUE))
            assert board['image_layout'] == 'comparison_2x2'
            assert board['image_rect'] == dict(x=0, y=0, width=128, height=64)
            comparison = board['comparison']
            assert comparison['visual_changed_runs'] == RUNS and comparison['region_changed_runs'] == []
            assert comparison['visual_changed_pixels'] == comparison['shown_visual_changed_pixels'] == 8
            assert comparison['region_changed_pixels'] == comparison['shown_region_changed_pixels'] == 0
            assert comparison['visual_changed_bounds'] == [62, 30, 66, 32]
            assert comparison['region_changed_bounds'] is None
            assert comparison['panels'] == {
                'before': dict(x=0, y=0, width=128, height=64),
                'after': dict(x=128, y=0, width=128, height=64),
                'rgba_changes': dict(x=0, y=64, width=128, height=64),
                'ownership_changes': dict(x=128, y=64, width=128, height=64)}
            assert_png(tmp_path/'wide-silhouette-right.png', pixels(BLUE), comparison=True)
            assert checkpoint(draft_path)['seen'] == list(range(128*64))
            flats = rpc('draft_advance', 'wide-flats', expected_revision=3)
            assert (flats['phase'], flats['revision']) == ('flats', 4)
            assigned = rpc('draft_batch', 'wide-region', expected_revision=4,
                           operations=[dict(op='region', role='patch', runs=RUNS)])
            assert (assigned['phase'], assigned['revision'], assigned['regions']) == ('flats', 5, {'patch': 8})
            masks = rpc('draft_read', 'wide-masks', query=dict(include_region_runs=True))
            assert masks['region_runs'] == {'patch': RUNS} and masks['region_runs_revision'] == 5
            assert masks['opaque_pixels'] == 8 and masks['uncovered_pixels'] == 0
            revision = 5
            for phase, following in (('flats', 'shading'), ('shading', 'details'), ('details', 'ready'), ('ready', None)):
                for x, side in ((0, 'left'), (64, 'right')):
                    scale = 2 if phase == 'ready' and side == 'right' else 1
                    request = 'wide-'+phase+'-'+side
                    preview = rpc('draft_preview', request, query=dict(query, x=x, scale=scale))
                    assert (preview['phase'], preview['revision']) == (phase, revision)
                    indexed(preview, x, pixels(BLUE))
                    assert preview['image_rect'] == dict(x=0, y=0, width=128, height=64)
                    assert preview.get('image_scale', 1) == scale
                    assert_png(tmp_path/(request+'.png'), pixels(BLUE), scale=scale)
                    private = checkpoint(draft_path)
                    assert private['seen_revision'] == revision
                    assert private['seen'] == ([y*128+i for y in range(64) for i in range(64)] if x == 0 else list(range(128*64)))
                    assert private['workflow']['regions'] == {'patch': sorted(AREA)}
                    assert_layers(private['workflow']['document'], source, assigned=True, phase=phase)
                if following:
                    advanced = rpc('draft_advance', 'wide-'+following, expected_revision=revision)
                    revision += 1
                    assert (advanced['phase'], advanced['revision']) == (following, revision)
            before_offer = resource()
            assert before_offer['consent'] == 'approved' and before_offer['remaining_commands'] == 12
            accepted = rpc('draft_offer', 'wide-offer', expected_revision=revision)
            assert (accepted['status'], accepted['applied'], accepted['working_revision']) == ('accepted', True, 3)
            assert accepted['phase'] == 'ready' and accepted['revision'] == 8
            assert accepted['edit']['protected_pixels_unchanged']
            assert accepted['edit']['changed_pixels'] == 8
            completed = resource()
            assert completed['consent'] == 'applied'
            assert completed['completion'] == dict(draft_id=scope['draft_id'], working_revision=3)
            private = checkpoint(draft_path)
            assert private['status'] == 'accepted' and len(private['receipts']) == 19
            assert 'wide-incomplete' not in private['receipts'] and 'wide-compare-too-large' not in private['receipts']
            assert [(stage['phase'], stage['document']['revision']) for stage in private['stages']] == [
                ('silhouette', 3), ('flats', 5), ('shading', 6), ('details', 7)]
            for index, stage in enumerate(private['stages']):
                assert stage['regions'] == ({} if index == 0 else {'patch': sorted(AREA)})
                assert_layers(stage['document'], source, assigned=index > 0, phase=stage['phase'])
            final_grant = checkpoint(link_path)['grant']
            assert {key: value for key, value in final_grant.items() if key != 'calls'} == {
                key: value for key, value in grant.items() if key != 'calls'}
            assert set(final_grant['calls']) == {request for _, request, _ in SCHEDULE}
            assert len(final_grant['calls']) == 21
            write_json(tmp_path/'wide-applied-grant-checkpoint.json', final_grant)
            write_json(tmp_path/'wide-accepted-draft-checkpoint.json', private)
            applied = checkpoint(working_path)['session']
            assert applied['identity'] == identity and applied['document']['revision'] == 3
            assert_layers(applied['document'], source, assigned=True, phase='ready')
            assert applied['undo'] == source_session['undo']+[source] and applied['redo'] == []
            receipt_id = 'ai_'+scope['draft_id'][:60]
            assert dict(applied['receipts'])[receipt_id][1] == dict(request_id=receipt_id, revision=3)
            write_json(project/'mcp_done.json', {})
            for name, number, layers in (('applied', 3, 6), ('undone', 4, 1), ('redone', 5, 6)):
                assert wait_json(project/('native-'+name+'.json')) == dict(revision=number, layers=layers, width=128, height=64, manual_preserved=True)
                stored = checkpoint(working_path)
                session = stored['session']
                assert session['identity'] == identity and session['document']['revision'] == number
                if name == 'applied':
                    assert session == applied
                elif name == 'undone':
                    assert session['document'] == dict(source, revision=4)
                    assert session['undo'] == source_session['undo'] and session['redo'] == [applied['document']]
                else:
                    assert session['document'] == dict(applied['document'], revision=5)
                    assert session['undo'] == source_session['undo']+[dict(source, revision=4)] and session['redo'] == []
                    redone_resource = resource()
                    assert redone_resource['consent'] == 'applied'
                    assert redone_resource['completion'] == dict(draft_id=scope['draft_id'], working_revision=5)
                assert session['receipts'][:len(source_session['receipts'])] == source_session['receipts']
                write_json(tmp_path/('wide-'+name+'-checkpoint.json'), stored)
                ack = {'applied': 'mcp_applied_checked.json', 'undone': 'mcp_undo_checked.json', 'redone': 'mcp_redo_checked.json'}[name]
                write_json(project/ack, {})
            evidence = wait_json(project/'native-verified.json')
            assert evidence == dict(fixture='wide_ai_roundtrip', width=128, height=64, source_revision=2,
                apply_revision=3, undo_revision=4, redo_revision=5, applied_layers=6, undo_layers=1, redo_layers=6,
                one_undo=True, manual_preserved=True, native_consent=True,
                input_route='Window.push_input (automated fixture)', screenshot='native-roundtrip.png')
            assert (tmp_path/'native-roundtrip.png').stat().st_size > 1000
            assert tuple(calls) == SCHEDULE and len(resources) == 8
            assert client.sequence == 31
            write_json(tmp_path/'wide-budget.json', dict(graphics_commands=len(calls), refused=2,
                remaining_after_offer=11, connection_reads=len(resources), total_stdio_rpc=31, automatic_renewal=False))
        finally:
            client.close()

    run_native_roundtrip(tmp_path, 'wide_ai_roundtrip', 'GRAPHICS_WIDE_AI_NATIVE_STDIO_OK',
                         scenario_directory='graphics', editor_plugin=True, interaction=interact)
