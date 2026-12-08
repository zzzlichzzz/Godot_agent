"""Revision and identity oracles shared by future UI and provider adapters."""
from copy import deepcopy
import pytest

from python.kernel.errors import AppError
from python.modules.modeling.sessions.app import ModelingSessions
from .support import FakeDocumentCore

IDENTITY = dict(project_id='project', chat_id='chat', session_id='session', model_id='m')
ADD = [dict(op='add', id='box', type='box')]


def session():
    core = ModelingSessions.compose(FakeDocumentCore())
    return core.session(core.new('m'), IDENTITY)


def test_detached_state_and_receipt_and_retry_never_reexecute():
    s = session()
    receipt = s.transact(IDENTITY, 0, 'one', ADD)
    receipt['affected_ids'].clear()
    copy = s.document
    copy['elements'].clear()
    assert len(s.document['elements']) == 1
    assert s.transact(IDENTITY, 0, 'one', ADD)['affected_ids'] == ['box']
    assert s.document['revision'] == 1
    with pytest.raises(AppError, match='different data'):
        s.transact(IDENTITY, 1, 'one', [dict(op='rename', name='other')])


def test_atomic_batch_undo_redo_are_single_steps_with_monotonic_revisions():
    s = session()
    s.transact(IDENTITY, 0, 'one', ADD+[dict(op='rename', name='renamed')])
    assert s.history(IDENTITY, 1, 'undo', 'undo')['revision'] == 2
    assert not s.document['elements'] and s.document['name'] == 'Model'
    assert s.history(IDENTITY, 2, 'redo', 'redo')['revision'] == 3
    assert len(s.document['elements']) == 1 and s.document['name'] == 'renamed'
    # Idempotent undo retry does not undo the later redo.
    assert s.history(IDENTITY, 1, 'undo', 'undo')['revision'] == 2
    assert s.document['revision'] == 3


def test_draft_identity_is_distinct_and_cannot_modify_working_history():
    s = session()
    draft = s.fork(IDENTITY, 'proposal')
    assert draft.identity == dict(IDENTITY, draft_id='proposal')
    with pytest.raises(AppError):
        draft.transact(IDENTITY, 0, 'wrong', ADD)
    draft.transact(draft.identity, 0, 'draft-add', ADD)
    assert s.document['revision'] == 0 and not s.document['elements']
    with pytest.raises(AppError):
        s.history(IDENTITY, 0, 'no-history', 'undo')
    accepted = s.accept(IDENTITY, 0, 'accept', draft)
    assert accepted['revision'] == 1 and len(s.document['elements']) == 1
    assert s.accept(IDENTITY, 0, 'accept', draft) == accepted
    s.history(IDENTITY, 1, 'undo-accept', 'undo')
    assert not s.document['elements']


def test_manual_edit_even_after_undo_permanently_invalidates_old_draft():
    s = session()
    draft = s.fork(IDENTITY, 'proposal')
    draft.transact(draft.identity, 0, 'draft-add', ADD)
    s.transact(IDENTITY, 0, 'rename', [dict(op='rename', name='new')])
    s.history(IDENTITY, 1, 'undo', 'undo')
    before = s._core.serialize(s.document)
    with pytest.raises(AppError) as error:
        s.accept(IDENTITY, 2, 'accept', draft)
    assert error.value.kind == 'conflict'
    assert s._core.serialize(s.document) == before and not draft.closed


@pytest.mark.parametrize('field', list(IDENTITY))
def test_foreign_identity_cannot_mutate_or_accept(field):
    s = session()
    foreign = dict(IDENTITY, **{field:'foreign'})
    with pytest.raises(AppError): s.transact(foreign, 0, 'x', ADD)
    other = ModelingSessions.compose(FakeDocumentCore())
    draft = other.session(other.new(foreign['model_id']), foreign).fork(foreign, 'draft')
    with pytest.raises(AppError): s.accept(IDENTITY, 0, 'accept', draft)
    assert s.document['revision'] == 0


def test_failure_stale_revision_rejection_and_closed_draft_leave_no_undo():
    s = session()
    for revision, ops in [(1, ADD), (0, ADD+[dict(op='delete', ids=['missing'])])]:
        with pytest.raises(AppError): s.transact(IDENTITY, revision, 'bad', ops)
    assert s.document['revision'] == 0
    with pytest.raises(AppError): s.history(IDENTITY, 0, 'undo', 'undo')
    draft = s.fork(IDENTITY, 'proposal')
    draft.reject(draft.identity)
    with pytest.raises(AppError): draft.transact(draft.identity, 0, 'late', ADD)
    with pytest.raises(AppError): s.accept(IDENTITY, 0, 'accept', draft)


def test_evicted_id_never_runs_again_and_history_is_bounded():
    s = session()
    for i in range(260):
        s.transact(IDENTITY, i, 'request_'+str(i), [dict(op='rename', name=str(i))])
    before = deepcopy(s.document)
    with pytest.raises(AppError):
        s.transact(IDENTITY, 260, 'request_0', [dict(op='rename', name='replay')])
    assert s.document == before and len(s._receipts) == 256 and len(s._undo) == 32
    for i in range(32): s.history(IDENTITY, 260+i, 'undo_'+str(i), 'undo')
    with pytest.raises(AppError): s.history(IDENTITY, 292, 'extra', 'undo')
