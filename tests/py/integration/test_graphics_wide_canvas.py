"""True rectangular artwork via the public dispatcher and durable graphics ports."""
import copy
import json
from base64 import b64decode
from contextlib import contextmanager
from pathlib import Path
import pytest
from python.formats.png import decode
from python.runtime.bootstrap import build_agent
from tests.py.integration.test_modeling_workspace import assembled
from tests.py.integration.test_graphics_ai import call
from tests.py.integration.test_graphics_publication import invoke

BLUE = [20, 60, 200, 255]
RED = [220, 40, 60, 255]
PLAN = dict(brief='Synthetic native rectangle', light='none', roles={'body': [BLUE]*3})
LEFT = dict(x=0, y=0, width=64, height=64)
RIGHT = dict(x=64, y=0, width=64, height=64)


@contextmanager
def drawing(tmp_path, width=128, height=64, *, source=False):
    agent, ports = assembled(tmp_path)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='Synthetic rectangular fixture', width=width, height=height)['identity']
    if source:
        invoke(agent, ports, action='batch', identity=identity, expected_revision=0, request_id='source',
               operations=[dict(op='paint', layer='layer_1', points=[[width-1, height-1]], color=RED, size=1)])
    context = invoke(agent, ports, action='ai_context', identity=identity)
    scope = dict(ticket_id='ticket_test', draft_id='draft_test', context=context,
                 transport='panel', recipient=dict(kind='browser', name='local-test'))
    with ports['graphics_ai_authority'].approve(scope), ports['graphics_ai_authority'].grant('manual'):
        yield agent, ports, identity


def saved(ports, identity):
    draft = ports['graphics_drafts']._path('draft_test')
    working = ports['graphics_store']._path(identity['document_id'])
    return Path(draft).read_bytes(), Path(working).read_bytes()


def rgba(view):
    return b''.join(bytes(view['palette'][i]) for row in view['indices'] for i in row)


def seed(agent, identity, **plan):
    created = call(agent, identity, 'draft_create', 'create', plan=dict(copy.deepcopy(PLAN), **plan))
    return call(agent, identity, 'draft_batch', 'shape', expected_revision=created['revision'], operations=[
        dict(op='paint', points=[[0, 0]], color=BLUE, size=1),
        dict(op='paint', points=[[127, 63]], color=RED, size=1)])


@pytest.mark.parametrize('width,height,accepted', [
    (64, 64, True), (65, 1, True), (65, 64, True), (128, 1, True), (128, 64, True),
    (129, 1, False), (129, 64, False), (1, 65, False), (64, 65, False), (65, 65, False), (64, 128, False),
])
def test_public_canvas_dimension_boundaries_are_exact(tmp_path, width, height, accepted):
    with drawing(tmp_path, width, height) as (agent, ports, identity):
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        answer = call(agent, identity, 'draft_create', 'create', plan=PLAN, ok=accepted)
        assert ports['graphics_store'].load(identity['document_id']) == working
        if accepted:
            doc = ports['graphics_drafts'].load('draft_test')['workflow']['document']
            assert (doc['width'], doc['height']) == (width, height) and len(b64decode(doc['layers'][1]['pixels'])) == width*height*4
            assert answer['revision'] == 0 and answer['phase'] == 'silhouette'
        else:
            assert answer['kind'] == 'invalid_input' and ports['graphics_drafts'].load('draft_test') is None


@pytest.mark.parametrize('field,value', [('width', 0), ('width', True), ('width', 128.0), ('width', '128'),
                                       ('width', None), ('height', 0), ('height', False), ('height', 64.0), ('height', '64')])
def test_public_creation_refuses_malformed_dimensions_without_a_document(tmp_path, field, value):
    agent, ports = assembled(tmp_path)
    arguments = dict(action='new', request_id='bad', chat_id='manual', name='Malformed', width=128, height=64)
    with ports['graphics_manual'].grant(): answer = agent.call('graphics_workspace', dict(arguments, **{field: value}))
    assert not answer['ok'] and answer['kind'] == 'invalid_input'
    assert ports['graphics_store'].ids() == [] and ports['graphics_drafts'].ids() == []


@pytest.mark.parametrize('width,height,tile_width,tile_height,accepted', [
    (64, 64, 32, 32, True), (64, 64, 33, 1, False), (64, 64, 1, 33, False),
    (65, 64, 64, 64, True), (65, 64, 65, 1, False), (128, 64, 64, 64, True),
    (128, 64, 65, 1, False), (128, 64, 1, 65, False),
])
def test_public_tile_limit_depends_only_on_approved_canvas_width(tmp_path, width, height, tile_width, tile_height, accepted):
    with drawing(tmp_path, width, height) as (agent, ports, identity):
        call(agent, identity, 'draft_create', 'create', plan=PLAN)
        call(agent, identity, 'draft_preview', 'partial', query=dict(x=0, y=0, width=1, height=1))
        before = saved(ports, identity)
        answer = call(agent, identity, 'draft_preview', 'tile', ok=accepted,
                      query=dict(x=0, y=0, width=tile_width, height=tile_height))
        if accepted:
            assert decode(b64decode(answer['png_b64']))[:2] == (tile_width, tile_height)
            assert len(ports['graphics_drafts'].load('draft_test')['seen']) == tile_width*tile_height
        else:
            assert answer['kind'] == 'invalid_input' and saved(ports, identity) == before
            assert ports['graphics_drafts'].load('draft_test')['seen'] == [0]


def test_two_addressed_tiles_credit_true_8192_and_replays_never_credit_a_new_revision(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        shaped = seed(agent, identity); revision = shaped['revision']
        overview = call(agent, identity, 'draft_preview', 'left', query=dict(LEFT, view='canvas', scale=2))
        assert decode(b64decode(overview['png_b64']))[:2] == (256, 128)
        assert rgba(overview) == bytes(BLUE)+bytes(4095*4) and overview['mask'] == ['1'+'0'*63]+['0'*64]*63
        state = ports['graphics_drafts'].load('draft_test')
        assert state['seen_revision'] == revision and len(state['seen']) == 4096 and 8191 not in state['seen']
        before = saved(ports, identity)
        assert call(agent, identity, 'draft_advance', 'unseen', expected_revision=revision, ok=False)['kind'] == 'denied'
        assert saved(ports, identity) == before
        second = call(agent, identity, 'draft_preview', 'right', query=RIGHT)
        assert rgba(second) == bytes(4095*4)+bytes(RED) and second['mask'] == ['0'*64]*63+['0'*63+'1']
        assert ports['graphics_drafts'].load('draft_test')['seen'] == list(range(8192))
        changed = call(agent, identity, 'draft_batch', 'change', expected_revision=revision,
                       operations=[dict(op='paint', points=[[64, 0]], color=BLUE, size=1)])
        before = saved(ports, identity)
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        assert call(resumed, identity, 'draft_preview', 'left', query=dict(LEFT, view='canvas', scale=2)) == overview
        assert call(resumed, identity, 'draft_preview', 'right', query=RIGHT) == second
        assert saved(ports, identity) == before
        assert call(resumed, identity, 'draft_advance', 'stale-coverage', expected_revision=changed['revision'], ok=False)['kind'] == 'denied'
        call(resumed, identity, 'draft_preview', 'new-left', query=LEFT)
        state = ports['graphics_drafts'].load('draft_test')
        assert state['seen_revision'] == changed['revision'] and len(state['seen']) == 4096
        assert call(resumed, identity, 'draft_advance', 'still-partial', expected_revision=changed['revision'], ok=False)['kind'] == 'denied'
        call(resumed, identity, 'draft_preview', 'new-right', query=RIGHT)
        assert ports['graphics_drafts'].load('draft_test')['seen'] == list(range(8192))
        assert call(resumed, identity, 'draft_advance', 'flats', expected_revision=changed['revision'])['phase'] == 'flats'


def test_comparison_checkerboard_nn_and_256_output_edge_are_unchanged(tmp_path):
    with drawing(tmp_path, source=True) as (agent, ports, identity):
        shaped = seed(agent, identity); baseline = shaped['comparison_pair']['from_revision']
        query = dict(x=63, y=1, width=64, height=63, scale=2, background='checkerboard', compare_to_revision=baseline)
        before = saved(ports, identity)[1]
        view = call(agent, identity, 'draft_preview', 'comparison', query=query)
        assert view['image_layout'] == 'comparison_2x2' and view['image_rect'] == dict(x=63, y=1, width=64, height=63)
        w, h, pixels = decode(b64decode(view['png_b64'])); assert (w, h) == (256, 252)
        assert rgba(view) == bytes(64*63*4) and view['mask'] == ['0'*64]*63
        for yy in range(h):
            for xx in range(w):
                gray = 232 if ((63+(xx % 128)//2)//4+(1+(yy % 126)//2)//4) % 2 == 0 else 208
                assert pixels[(yy*w+xx)*4:(yy*w+xx)*4+4] == bytes([gray, gray, gray, 255])
        snapshot = saved(ports, identity)
        for request, extra in [('overscale', dict(scale=3)), ('overcanvas', dict(view='canvas', scale=2))]:
            failure = call(agent, identity, 'draft_preview', request, query=dict(query, **extra), ok=False)
            assert failure['kind'] == 'invalid_input' and saved(ports, identity) == snapshot
        whole = call(agent, identity, 'draft_preview', 'whole-comparison', query=dict(LEFT, view='canvas', compare_to_revision=baseline))
        assert decode(b64decode(whole['png_b64']))[:2] == (256, 128)
        assert whole['comparison']['visual_changed_pixels'] == 1 and whole['comparison']['visual_changed_runs'] == [[0, 0, 0]]
        assert saved(ports, identity)[1] == before


def test_discovery_retains_legacy_scalars_and_documents_the_conditional_rectangle_contract(tmp_path):
    agent, _ = assembled(tmp_path)
    discover = agent.call('graphics_skill', dict(command='discover'))['result']
    assert discover['version'] == '1.10.0'
    assert discover['limits'] == dict(canvas=64, tile=32, commands=32, seconds=300, canvas_width=128, canvas_height=64, wide_tile=64)
    guidance = '\n'.join(agent.call('graphics_skill', dict(command='load', section=name))['result']['content'] for name in discover['sections'])
    for phrase in ('65..128', '1..64', 'legacy', 'two 64x64', '8192', '32 commands', '300 seconds',
                   '30000', 'smaller addressed tiles', 'true 128x64', 'never resize', 'canvas_width', 'wide_tile'):
        assert phrase in guidance
    assert 'SVG' not in guidance and 'source-edit' not in guidance


def test_low_color_wide_tiles_fit_existing_indexed_feedback_but_not_every_source_can(tmp_path):
    from python.modules.graphics.editor.ai_preview import preview
    from python.modules.graphics.editor.domain.document import new_document, packed
    from python.modules.graphics.editor.domain.workflow import begin
    with drawing(tmp_path) as (agent, ports, identity):
        seed(agent, identity)
        view = call(agent, identity, 'draft_preview', 'indexed', query=LEFT)
        feedback = {key: value for key, value in view.items() if key != 'png_b64'}
        assert len(json.dumps(feedback, ensure_ascii=False)) < 30000
        assert len(view['indices']) == 64 and all(len(row) == 64 for row in view['indices'])
        assert saved(ports, identity)[1]
    # Existing arbitrary-color source can exceed the browser/API text cap; no transport limit is raised.
    source = new_document('many_colors', 'Synthetic distinct-color source', 128, 64)
    source['layers'][0]['pixels'] = packed(b''.join(bytes([at % 256, at//256, 71, 255]) for at in range(8192)))
    state = begin(source, PLAN['roles'], PLAN['brief'], PLAN['light'])
    large, covered = preview(state, LEFT)
    assert len(covered) == 4096 and len(large['palette']) == 4096
    assert len(json.dumps({k: v for k, v in large.items() if k != 'png_b64'}, ensure_ascii=False)) > 30000
    small, covered = preview(state, dict(x=0, y=0, width=16, height=16))
    assert len(covered) == 256 and len(json.dumps({k: v for k, v in small.items() if k != 'png_b64'}, ensure_ascii=False)) < 30000
