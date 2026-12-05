"""One actual module dispatcher, private WAL drafts and atomic ordinary history."""
from contextlib import contextmanager
import copy
import pytest
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_modeling_workspace import assembled

PLAN = dict(brief='Small blue synthetic figure', light='top_left',
    roles={'body': [[8, 20, 60, 255], [20, 60, 200, 255], [120, 180, 255, 255]]})


@contextmanager
def drawing(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual', name='Test', width=4, height=4)['identity']
    context = invoke(agent, ports, action='ai_context', identity=identity)
    scope = dict(ticket_id='ticket_test', draft_id='draft_test', context=context,
                 transport='panel', recipient=dict(kind='browser', name='local-test'))
    with ports['graphics_ai_authority'].approve(scope), ports['graphics_ai_authority'].grant('manual'):
        yield agent, ports, identity


def call(agent, identity, command, request, ok=True, **kwargs):
    answer = agent.call('graphics_ai', dict(command=command, identity=identity,
        draft_id='draft_test', request_id=request, **kwargs))
    assert answer['ok'] == ok, answer
    return answer['result'] if ok else answer


def preview(agent, identity, request):
    return call(agent, identity, 'draft_preview', request, query=dict(x=0, y=0, width=4, height=4))


def test_real_draft_preserves_working_pixels_until_ready_and_applies_one_undo(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        original = ports['graphics_store'].load(identity['document_id'])
        skill = agent.call('graphics_skill', dict(command='load', section='workflow'))
        assert skill['ok'] and 'silhouette' in skill['result']['content']
        call(agent, identity, 'draft_create', 'create', plan=PLAN)
        call(agent, identity, 'draft_batch', 'silhouette', expected_revision=0,
             operations=[dict(op='rectangle', rect=[1, 1, 2, 2], color=[0, 0, 0, 255], filled=True)])
        assert call(agent, identity, 'draft_advance', 'unseen', expected_revision=1, ok=False)['kind'] == 'denied'
        image = preview(agent, identity, 'preview-silhouette')
        assert image['mask'] == ['0000', '0110', '0110', '0000'] and image['mimeType'] == 'image/png'
        call(agent, identity, 'draft_advance', 'to-flats', expected_revision=1)
        call(agent, identity, 'draft_batch', 'flats', expected_revision=2,
             operations=[dict(op='region', role='body', runs=[[1, 1, 2], [2, 1, 2]])])
        preview(agent, identity, 'preview-flats')
        call(agent, identity, 'draft_advance', 'to-shading', expected_revision=3)
        call(agent, identity, 'draft_batch', 'shade', expected_revision=4,
             operations=[dict(op='shade', role='body', tone='shadow', runs=[[2, 1, 2]]),
                         dict(op='shade', role='body', tone='light', runs=[[1, 1, 1]])])
        preview(agent, identity, 'preview-shading')
        call(agent, identity, 'draft_advance', 'to-details', expected_revision=5)
        preview(agent, identity, 'preview-details')
        call(agent, identity, 'draft_advance', 'to-ready', expected_revision=6)
        preview(agent, identity, 'preview-ready')
        assert ports['graphics_store'].load(identity['document_id']) == original
        receipt = call(agent, identity, 'draft_offer', 'apply', expected_revision=7)
        assert receipt['applied'] and receipt['working_revision'] == 1
        assert receipt['status'] == 'accepted'
        workflow = agent.call('graphics_skill', dict(command='load', section='workflow'))
        assert workflow['ok'] and f"status:'{receipt['status']}'" in workflow['result']['content']
        assert call(agent, identity, 'draft_offer', 'apply', expected_revision=7) == receipt
        current = ports['graphics_store'].load(identity['document_id'])
        assert current['dirty'] and len(current['session']['undo']) == 1
        assert current['session']['document']['layers'][0] == original['session']['document']['layers'][0]
    invoke(agent, ports, action='undo', identity=identity, expected_revision=1, request_id='undo')
    undone = ports['graphics_store'].load(identity['document_id'])['session']['document']
    assert undone['layers'] == original['session']['document']['layers']
    assert sorted(p.name for p in (tmp_path/'project').iterdir()) == ['project.godot']


def test_scope_replay_and_atomic_stage_guards(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        first = call(agent, identity, 'draft_create', 'create', plan=PLAN)
        assert call(agent, identity, 'draft_create', 'create', plan=PLAN) == first
        assert call(agent, identity, 'draft_create', 'create', plan=dict(PLAN, light='front'), ok=False)['kind'] == 'conflict'
        draft = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        assert call(agent, identity, 'draft_batch', 'bad', expected_revision=0, operations=[
            dict(op='rectangle', rect=[1, 1, 2, 2], color=[0, 0, 0, 255], filled=True),
            dict(op='paint', layer='layer_1', points=[[0, 0]], color=[0, 0, 0, 255], size=1)], ok=False)['kind'] == 'invalid_input'
        assert ports['graphics_drafts'].load('draft_test') == draft
        invoke(agent, ports, action='batch', identity=identity, expected_revision=0, request_id='manual', operations=[dict(op='document_set', name='Changed')])
        assert call(agent, identity, 'draft_read', 'stale', ok=False)['kind'] == 'stale_plan'
    assert not agent.call('graphics_ai', dict(command='draft_read', identity=identity, draft_id='draft_test', request_id='outside'))['ok']


@pytest.mark.parametrize('background', ['transparent', 'checkerboard'])
def test_canvas_context_does_not_approve_uninspected_tiles(tmp_path, background):
    with drawing(tmp_path) as (agent, ports, identity):
        call(agent, identity, 'draft_create', 'create', plan=PLAN)
        call(agent, identity, 'draft_batch', 'shape', expected_revision=0,
             operations=[dict(op='rectangle', rect=[1, 1, 2, 2], color=[0, 0, 0, 255], filled=True)])
        working = ports['graphics_store'].load(identity['document_id'])
        overview = call(agent, identity, 'draft_preview', 'overview',
                        query=dict(x=0, y=0, width=2, height=2, view='canvas', scale=4, background=background))
        assert overview['image_scale'] == 4 and overview['image_rect'] == dict(x=0, y=0, width=4, height=4)
        assert overview.get('image_background', 'transparent') == background
        assert [0, 0, 0, 0] in overview['palette']
        assert ports['graphics_store'].load(identity['document_id']) == working
        assert call(agent, identity, 'draft_advance', 'unseen', expected_revision=1, ok=False)['kind'] == 'denied'
        for x, y in [(2, 0), (0, 2), (2, 2)]:
            call(agent, identity, 'draft_preview', f'tile-{x}-{y}', query=dict(x=x, y=y, width=2, height=2, view='canvas'))
        assert call(agent, identity, 'draft_advance', 'seen', expected_revision=1)['phase'] == 'flats'


def test_apply_retry_after_working_checkpoint_committed_before_draft_receipt(tmp_path, monkeypatch):
    from tests.py.integration.test_graphics_turn import actions
    with drawing(tmp_path) as (agent, ports, identity):
        commands = [dict(row) for row in actions(identity) if row['action'] == 'graphics_ai']
        for row in commands[:-1]:
            row.pop('action'); answer = agent.call('graphics_ai', row); assert answer['ok'], answer
        offer = commands[-1]; offer.pop('action')
        drafts = ports['graphics_drafts']; save = drafts.save
        def interrupted(key, expected, checkpoint):
            if checkpoint['status'] == 'accepted': raise OSError('injected crash after working commit')
            return save(key, expected, checkpoint)
        monkeypatch.setattr(drafts, 'save', interrupted)
        failed = agent.call('graphics_ai', offer)
        assert failed['kind'] == 'internal'
        committed = ports['graphics_store'].load(identity['document_id'])
        assert committed['session']['document']['revision'] == 1 and len(committed['session']['undo']) == 1
        monkeypatch.setattr(drafts, 'save', save)
        recovered = agent.call('graphics_ai', offer)
        assert recovered['ok'] and recovered['result']['applied']
        assert ports['graphics_store'].load(identity['document_id'])['session'] == committed['session']
        assert drafts.load('draft_test')['status'] == 'accepted'
