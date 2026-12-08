"""Bound repeated work, not validation, authority, history, or serialized byte budgets."""
from copy import deepcopy
import json

import pytest

from python.kernel.errors import AppError
from python.modules.modeling.editor import serialization
from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.editor.domain import document
from python.modules.modeling.sessions import checkpoint, session
from python.modules.modeling.sessions.app import ModelingSessions
from tests.py.integration.test_modeling_ai import assembled_ai, approved_scope, call


def history(draft=True):
    core = ModelingSessions.compose(ModelingCore())
    owner = dict(project_id='project', chat_id='chat', session_id='session', model_id='model')
    working = core.session(core.new('model', 'History'), owner)
    geometry = dict(vertices=[dict(id='a', position=[0, 0, 0]),
        dict(id='b', position=[1, 0, 0]), dict(id='c', position=[0, 1, 0])],
        faces=[dict(id='face', material='default', uv_island='island', corners=[
            dict(id='ca', vertex='a', uv=[0, 0]), dict(id='cb', vertex='b', uv=[1, 0]),
            dict(id='cc', vertex='c', uv=[0, 1])])],
        uv_islands=[dict(id='island', faces=['face'])])
    working.transact(owner, 0, 'mesh', [dict(op='upgrade_schema', version=5),
                                     dict(op='add', id='mesh', type='mesh', geometry=geometry)])
    value = working.fork(owner, 'draft') if draft else working
    for revision in (1, 2, 3):
        value.transact(value.identity, revision, 'rename'+str(revision),
                       [dict(op='rename', name='Name'+str(revision))])
    value.history(value.identity, 4, 'undo', 'undo')
    return core, value


def geometry_counter(monkeypatch):
    calls = []
    original = document.validate_mesh_geometry

    def checked(value, *args):
        calls.append(True)
        return original(value, *args)

    monkeypatch.setattr(document, 'validate_mesh_geometry', checked)
    return calls


@pytest.mark.parametrize('draft', [False, True])
def test_restore_validates_each_persisted_mesh_snapshot_once(monkeypatch, draft):
    core, value = history(draft)
    saved = core.checkpoint(value)
    before = deepcopy(saved)
    calls = geometry_counter(monkeypatch)
    restored = core.restore(saved)
    snapshots = [saved['document'], *saved['undo'], *saved['redo']]
    if draft:
        snapshots.append(saved['base_document'])
    assert len(calls) == sum(row['type']=='mesh' for snap in snapshots for row in snap['elements'])
    assert core.checkpoint(restored) == before == saved
    saved['document']['elements'][0]['name'] = 'Foreign edit'
    assert restored.document['elements'][0]['name'] != 'Foreign edit'


def test_trim_sizes_owned_validated_history_without_rechecking_geometry(monkeypatch):
    core, value = history()
    before = core.checkpoint(value)
    calls = geometry_counter(monkeypatch)
    value._trim()
    assert calls == []
    assert core.checkpoint(value) == before


@pytest.mark.parametrize('where', ['document', 'base_document', 'undo', 'redo'])
def test_restore_still_checks_geometry_in_every_untrusted_snapshot(where):
    core, value = history()
    saved = core.checkpoint(value)
    target = saved[where][0] if where in ('undo', 'redo') else saved[where]
    target['elements'][0]['geometry']['faces'][0]['corners'][0]['vertex'] = 'absent'
    before = deepcopy(saved)
    with pytest.raises(AppError, match='corner reference or ID is invalid'):
        core.restore(saved)
    assert saved == before


def test_restore_keeps_exact_canonical_history_byte_limit(monkeypatch):
    core, value = history()
    saved = core.checkpoint(value)
    size = sum(len(core.serialize(row)) for row in [saved['document'], *saved['undo'], *saved['redo']])
    monkeypatch.setattr(checkpoint, 'HISTORY_BYTES', size)
    assert core.checkpoint(core.restore(saved)) == saved
    monkeypatch.setattr(checkpoint, 'HISTORY_BYTES', size-1)
    with pytest.raises(AppError, match='history budget'):
        core.restore(saved)


def test_restore_and_public_serializer_keep_per_document_byte_limit(monkeypatch):
    core, value = history()
    saved = core.checkpoint(value)
    size = len(core.serialize(saved['document']))
    monkeypatch.setattr(serialization, 'MAX_BYTES', size-1)
    with pytest.raises(AppError, match='8 MiB'):
        core.restore(saved)
    with pytest.raises(AppError, match='8 MiB'):
        core.serialize(saved['document'])


def test_trim_drops_oldest_history_once_using_unchanged_byte_accounting(monkeypatch):
    core, value = history()
    before = core.checkpoint(value)
    snapshots = [*before['undo'], *before['redo'], before['document']]
    sizes = [len(core.serialize(row)) for row in snapshots]
    monkeypatch.setattr(session, 'HISTORY_BYTES', sum(sizes[-2:]))
    value._trim()
    after = core.checkpoint(value)
    assert after['undo'] == []
    assert after['redo'] == before['redo']
    assert after['document'] == before['document']
    assert after['receipts'] == before['receipts']


def test_canonical_public_boundary_still_validates_and_normalizes():
    core, value = history()
    doc = value.document
    checked = core.validate(doc)
    expected = (json.dumps(checked, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':'), allow_nan=False)+'\n').encode('utf-8')
    assert core.serialize(doc) == expected
    doc['elements'][0]['geometry']['faces'][0]['corners'][0]['vertex'] = 'absent'
    with pytest.raises(AppError, match='corner reference or ID is invalid'):
        core.serialize(doc)


def setup_ai(tmp_path):
    agent, ports = assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        made = agent.call('modeling_workspace', dict(action='new', request_id='new',
                         chat_id='chat', name='Bounded validation work'))
    assert made['ok'], made
    identity = made['result']['identity']
    scope = approved_scope(agent, ports, identity)
    args = dict(identity=identity, draft_id='proposal')
    return agent, ports, scope, args


def draft_restore_counter(monkeypatch):
    calls = []
    original = checkpoint.restore

    def restore(saved, document_core):
        if saved.get('kind') == 'draft':
            calls.append(True)
        return original(saved, document_core)

    monkeypatch.setattr(checkpoint, 'restore', restore)
    return calls


def test_fresh_draft_reply_uses_own_session_but_retry_checks_persisted_checkpoint(tmp_path, monkeypatch):
    agent, ports, scope, common = setup_ai(tmp_path)
    calls = draft_restore_counter(monkeypatch)
    args = dict(common, command='draft_create', request_id='create', expected_revision=0)
    created = call(agent, ports['modeling_ai_authority'], 'modeling_ai', args, scope)
    assert calls == []
    repeated = call(agent, ports['modeling_ai_authority'], 'modeling_ai', args, scope)
    assert len(calls) == 1
    assert created == repeated


@pytest.mark.parametrize('command', ['draft_batch', 'draft_diagnostics'])
def test_draft_reply_does_not_restore_the_same_history_again(tmp_path, monkeypatch, command):
    agent, ports, scope, common = setup_ai(tmp_path)
    authority = ports['modeling_ai_authority']
    call(agent, authority, 'modeling_ai', dict(common, command='draft_create',
         request_id='create', expected_revision=0), scope)
    core = ports['modeling_core']
    calls = draft_restore_counter(monkeypatch)
    reads, original_read = [], core.read
    def tracked_read(*args, **kwargs):
        reads.append(True)
        return original_read(*args, **kwargs)
    monkeypatch.setattr(core, 'read', tracked_read)
    args = dict(common, command=command, request_id='reply')
    if command == 'draft_batch':
        args.update(expected_revision=0, operations=[dict(op='add', id='box', type='box')])
    result = call(agent, authority, 'modeling_ai', args, scope)
    assert len(calls) == 1
    assert len(reads) == (0 if command == 'draft_batch' else 1)
    if command == 'draft_batch':
        assert result['summary'] == result['receipt']['stats']
        assert result['summary'] is not result['receipt']['stats']
    assert result['revision'] == (1 if command == 'draft_batch' else 0)
    assert result['state'] == 'DRAFT'
    with ports['modeling_manual'].grant():
        working = agent.call('modeling_workspace', dict(action='state', identity=common['identity']))
    assert working['ok'] and working['result']['summary']['elements'] == 0


def test_replayed_batch_uses_current_summary_not_old_receipt_stats(tmp_path):
    agent, ports, scope, common = setup_ai(tmp_path)
    authority = ports['modeling_ai_authority']
    call(agent, authority, 'modeling_ai', dict(common, command='draft_create',
         request_id='create', expected_revision=0), scope)
    first = dict(common, command='draft_batch', request_id='first', expected_revision=0,
                 operations=[dict(op='add', id='first', type='box')])
    call(agent, authority, 'modeling_ai', first, scope)
    call(agent, authority, 'modeling_ai', dict(common, command='draft_batch', request_id='second',
         expected_revision=1, operations=[dict(op='add', id='second', type='box')]), scope)
    replay = call(agent, authority, 'modeling_ai', first, scope)
    assert replay['revision'] == 2 and replay['summary']['elements'] == 2
    assert replay['receipt']['revision'] == 1


def test_cancel_after_checkpoint_still_refuses_save_and_working_effects(tmp_path, monkeypatch):
    agent, ports, scope, common = setup_ai(tmp_path)
    authority = ports['modeling_ai_authority']
    call(agent, authority, 'modeling_ai', dict(common, command='draft_create',
         request_id='create', expected_revision=0), scope)
    drafts, store, core = ports['modeling_drafts'], ports['modeling_store'], ports['modeling_core']
    before_draft = drafts.load('proposal')
    before_working = store.load(common['identity']['model_id'])
    original, stopped = checkpoint.checkpoint, [False]

    def cancel(value):
        result = original(value)
        if result.get('kind') == 'draft' and result['document']['revision'] == 1:
            stopped[0] = True
        return result

    monkeypatch.setattr(checkpoint, 'checkpoint', cancel)
    with authority.approve(scope, cancelled=lambda: stopped[0]), authority.grant(common['identity']['chat_id']):
        result = agent.call('modeling_ai', dict(common, command='draft_batch', request_id='late',
            expected_revision=0, operations=[dict(op='add', id='box', type='box')]))
    assert result['kind'] == 'conflict' and result['message']
    assert drafts.load('proposal') == before_draft
    assert store.load(common['identity']['model_id']) == before_working


def test_history_revision_increment_keeps_integer_upper_bound_and_is_atomic():
    owner = dict(project_id='project', chat_id='chat', session_id='session', model_id='model')
    core = ModelingSessions.compose(ModelingCore())
    current = document.new_document('model')
    current['revision'] = 2**53-1
    current = document.validate(current)
    value = core.session(current, owner)
    previous = deepcopy(current)
    previous['revision'] -= 1
    value._undo.append(document.validate(previous))
    before = checkpoint.checkpoint(value)
    with pytest.raises(AppError, match='Integer outside the supported range'):
        value.history(owner, 2**53-1, 'revision-overflow', 'undo')
    assert checkpoint.checkpoint(value) == before


def test_accept_revision_increment_keeps_integer_upper_bound_and_is_atomic():
    owner = dict(project_id='project', chat_id='chat', session_id='session', model_id='model')
    core = ModelingSessions.compose(ModelingCore())
    current = document.new_document('model')
    current['revision'] = 2**53-1
    current = document.validate(current)
    working = core.session(current, owner)
    proposal = working.fork(owner, 'proposal')
    working_before = checkpoint.checkpoint(working)
    proposal_before = checkpoint.checkpoint(proposal)
    with pytest.raises(AppError, match='Integer outside the supported range'):
        working.accept(owner, 2**53-1, 'accept-overflow', proposal)
    assert checkpoint.checkpoint(working) == working_before
    assert checkpoint.checkpoint(proposal) == proposal_before
    assert not proposal.closed
