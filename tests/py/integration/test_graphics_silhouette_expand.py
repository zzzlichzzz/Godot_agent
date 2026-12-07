"""Private 6x6 flats expansion through the real dispatcher and disk adapters."""
import copy
from contextlib import contextmanager
from pathlib import Path
from tests.py.integration.test_modeling_workspace import assembled
from tests.py.integration.test_graphics_ai import call
from tests.py.integration.test_graphics_publication import invoke
from python.runtime.bootstrap import build_agent

BLUE = [20, 60, 200, 255]
ORANGE = [220, 80, 40, 255]
PLAN = dict(brief='Generic six by six additive correction', light='none',
            roles={'a': [BLUE]*3, 'b': [BLUE]*3, 'unused': [ORANGE]*3})
EXPAND = dict(op='silhouette_expand', role='a', runs=[[3, 3, 3]])


@contextmanager
def drawing6(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='Synthetic expansion fixture', width=6, height=6)['identity']
    invoke(agent, ports, action='batch', identity=identity, expected_revision=0, request_id='source',
           operations=[dict(op='paint', layer='layer_1', points=[[5, 5]], color=BLUE, size=1)])
    context = invoke(agent, ports, action='ai_context', identity=identity)
    scope = dict(ticket_id='ticket_test', draft_id='draft_test', context=context,
                 transport='panel', recipient=dict(kind='browser', name='local-test'))
    with ports['graphics_ai_authority'].approve(scope), ports['graphics_ai_authority'].grant('manual'):
        yield agent, ports, identity


def view(agent, identity, request, **query):
    return call(agent, identity, 'draft_preview', request,
                query=dict(x=0, y=0, width=6, height=6, **query))


def seed(agent, identity, *, big=False, edit=None):
    plan = copy.deepcopy(PLAN)
    if edit is not None: plan['edit'] = edit
    created = call(agent, identity, 'draft_create', 'create', plan=plan)
    shape = [dict(op='rectangle', rect=[0, 0, 6, 3], color=ORANGE, filled=True)] if big else [
        dict(op='paint', points=[[x, 1]], color=ORANGE, size=1) for x in (1, 2)]
    painted = call(agent, identity, 'draft_batch', 'shape', expected_revision=created['revision'], operations=shape)
    view(agent, identity, 'shape-view')
    flats = call(agent, identity, 'draft_advance', 'flats', expected_revision=painted['revision'])
    regions = [dict(op='region', role='a', runs=[[y, 0, 5] for y in range(3)])] if big else [
        dict(op='region', role=role, runs=[[1, x, x]]) for role, x in [('a', 1), ('b', 2)]]
    return call(agent, identity, 'draft_batch', 'owners', expected_revision=flats['revision'], operations=regions)


def disk_bytes(ports, identity):
    draft = Path(ports['graphics_drafts']._path('draft_test'))
    working = Path(ports['graphics_store']._path(identity['document_id']))
    return draft.read_bytes(), working.read_bytes()


def test_expand_persists_replays_compares_and_requires_current_full_preview(tmp_path):
    with drawing6(tmp_path) as (agent, ports, identity):
        seeded = seed(agent, identity); revision = seeded['revision']
        view(agent, identity, 'before')
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = disk_bytes(ports, identity)[1]
        expanded = call(agent, identity, 'draft_batch', 'expand', expected_revision=revision, operations=[EXPAND])
        assert expanded['phase'] == 'flats' and expanded['revision'] == revision+1
        assert expanded['last_effect']['region_changed_pixels'] == expanded['last_effect']['visual_changed_pixels'] == 1
        assert expanded['last_effect']['draft_changed_pixels'] == 2
        assert expanded['comparison_pair'] == dict(from_revision=revision, to_revision=revision+1, phase='flats')
        saved = copy.deepcopy(ports['graphics_drafts'].load('draft_test')); saved_bytes = disk_bytes(ports, identity)
        assert saved['stages'] == before['stages'] and saved['seen'] == before['seen']
        assert saved['seen_revision'] == before['seen_revision'] == revision
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        assert call(resumed, identity, 'draft_batch', 'expand', expected_revision=revision, operations=[EXPAND]) == expanded
        assert disk_bytes(ports, identity) == saved_bytes
        conflict = call(resumed, identity, 'draft_batch', 'expand', expected_revision=revision,
                        operations=[dict(EXPAND, role='unused')], ok=False)
        assert conflict['kind'] == 'conflict'
        stale = call(resumed, identity, 'draft_batch', 'stale', expected_revision=revision, operations=[EXPAND], ok=False)
        assert stale['kind'] == 'stale_plan' and stale['details']['current_revision'] == revision+1
        assert disk_bytes(ports, identity) == saved_bytes
        assert call(resumed, identity, 'draft_advance', 'unseen', expected_revision=revision+1, ok=False)['kind'] == 'denied'
        call(resumed, identity, 'draft_preview', 'partial', query=dict(x=0, y=0, width=1, height=1))
        assert call(resumed, identity, 'draft_advance', 'still-unseen', expected_revision=revision+1, ok=False)['kind'] == 'denied'
        image = view(resumed, identity, 'after', compare_to_revision=revision)
        assert image['mask'] == ['000000', '011000', '000000', '000100', '000000', '000000']
        comparison = image['comparison']
        assert comparison['visual_changed_pixels'] == comparison['region_changed_pixels'] == 1
        assert comparison['region_changed_bounds'] == [3, 3, 4, 4]
        assert comparison['region_changed_runs'] == [[3, 3, 3]]
        assert saved['workflow']['regions']['a'] == [7, 21]
        assert disk_bytes(ports, identity)[1] == working
        assert call(resumed, identity, 'draft_advance', 'shading', expected_revision=revision+1)['phase'] == 'shading'


def test_late_occupied_refusal_is_bounded_enriched_atomic_and_keeps_saved_bytes(tmp_path):
    with drawing6(tmp_path) as (agent, ports, identity):
        revision = seed(agent, identity, big=True)['revision']
        view(agent, identity, 'before')
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test')); original = disk_bytes(ports, identity)
        failed = call(agent, identity, 'draft_batch', 'late', expected_revision=revision, ok=False, operations=[
            dict(EXPAND, runs=[[4, 4, 4]]),
            dict(EXPAND, role='unused', runs=[[2, 0, 5], [0, 0, 5], [1, 0, 5], [5, 4, 5]])])
        assert failed['kind'] == 'invalid_input'
        assert failed['details'] == dict(reason='silhouette_expand_occupied', affected_count=18,
            affected_bounds=[0, 0, 6, 3], affected_sample=[[at % 6, at//6] for at in range(16)],
            sample_truncated=True, atomic=True, current_revision=revision, draft_unchanged=True)
        assert disk_bytes(ports, identity) == original and ports['graphics_drafts'].load('draft_test') == before
        assert 'late' not in before['receipts']
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        assert call(resumed, identity, 'draft_batch', 'late', expected_revision=revision, operations=[
            dict(EXPAND, runs=[[4, 4, 4]]),
            dict(EXPAND, role='unused', runs=[[2, 0, 5], [0, 0, 5], [1, 0, 5], [5, 4, 5]])], ok=False) == failed
        accepted = call(resumed, identity, 'draft_batch', 'retry', expected_revision=revision,
                        operations=[dict(EXPAND, role='unused', runs=[[5, 4, 5]])])
        assert accepted['revision'] == revision+1


def test_earlier_expansion_in_same_detached_batch_is_occupied_not_overwrite(tmp_path):
    with drawing6(tmp_path) as (agent, ports, identity):
        revision = seed(agent, identity)['revision']; before = disk_bytes(ports, identity)
        failed = call(agent, identity, 'draft_batch', 'duplicate', expected_revision=revision, ok=False,
                      operations=[EXPAND, dict(EXPAND, role='unused')])
        assert failed['details'] == dict(reason='silhouette_expand_occupied', affected_count=1,
            affected_bounds=[3, 3, 4, 4], affected_sample=[[3, 3]], sample_truncated=False,
            atomic=True, current_revision=revision, draft_unchanged=True)
        assert disk_bytes(ports, identity) == before


def test_expansion_uses_existing_wal_recovery_and_durable_receipt(tmp_path, monkeypatch):
    with drawing6(tmp_path) as (agent, ports, identity):
        revision = seed(agent, identity)['revision']; before = disk_bytes(ports, identity)
        store = ports['graphics_store']; original_atomic = store._atomic
        draft_path = ports['graphics_drafts']._path('draft_test')
        def crash_after_intent(path, payload):
            if path == draft_path: raise OSError('synthetic crash after private WAL intent')
            return original_atomic(path, payload)
        monkeypatch.setattr(store, '_atomic', crash_after_intent)
        failed = call(agent, identity, 'draft_batch', 'recoverable', expected_revision=revision, operations=[EXPAND], ok=False)
        assert failed['kind'] == 'internal' and disk_bytes(ports, identity) == before
        intent = Path(draft_path[:-5]+'.intent')
        assert intent.is_file()
        monkeypatch.setattr(store, '_atomic', original_atomic)
        recovered = ports['graphics_drafts'].load('draft_test')
        assert not intent.exists() and recovered['workflow']['document']['revision'] == revision+1
        assert recovered['workflow']['regions']['a'] == [7, 21]
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        reply = call(resumed, identity, 'draft_batch', 'recoverable', expected_revision=revision, operations=[EXPAND])
        assert reply == recovered['receipts']['recoverable']['result']
        assert disk_bytes(ports, identity)[1] == before[1]


def test_flats_expansion_offer_is_one_ordinary_undo_redo_preserving_source(tmp_path):
    with drawing6(tmp_path) as (agent, ports, identity):
        original = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        revision = seed(agent, identity)['revision']
        expanded = call(agent, identity, 'draft_batch', 'expand', expected_revision=revision,
                        operations=[EXPAND, dict(EXPAND, role='unused', runs=[[4, 2, 2]])])
        revision = expanded['revision']
        for phase in ('shading', 'details', 'ready'):
            view(agent, identity, 'view-'+phase)
            revision = call(agent, identity, 'draft_advance', phase, expected_revision=revision)['revision']
        assert call(agent, identity, 'draft_offer', 'unseen-offer', expected_revision=revision, ok=False)['kind'] == 'denied'
        view(agent, identity, 'ready-view')
        receipt = call(agent, identity, 'draft_offer', 'offer', expected_revision=revision)
        assert receipt['status'] == 'accepted' and receipt['applied'] and receipt['working_revision'] == 2
        current = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        assert len(current['session']['undo']) == len(original['session']['undo'])+1
        assert current['session']['document']['layers'][0] == original['session']['document']['layers'][0]
        assert call(agent, identity, 'draft_offer', 'offer', expected_revision=revision) == receipt
    invoke(agent, ports, action='undo', identity=identity, expected_revision=2, request_id='undo')
    assert ports['graphics_store'].load(identity['document_id'])['session']['document']['layers'] == original['session']['document']['layers']
    invoke(agent, ports, action='redo', identity=identity, expected_revision=3, request_id='redo')
    assert ports['graphics_store'].load(identity['document_id'])['session']['document']['layers'] == current['session']['document']['layers']
    assert sorted(p.name for p in (tmp_path/'project').iterdir()) == ['project.godot']
