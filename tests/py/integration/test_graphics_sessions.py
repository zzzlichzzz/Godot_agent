"""Private graphics state through actual native-authority and disk recovery adapters."""
from copy import deepcopy
from types import SimpleNamespace
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import new_document, decode_pixels
from python.modules.graphics.editor.session import Session, restore
from python.modules.graphics.editor.app import call
from python.substrate.editor.modeling_manual import ModelingManual
from python.substrate.store.modeling_store import ModelingStore


def identity():
    return dict(project_id='project_a', chat_id='chat_a', session_id='session_a', document_id='art_a')


def session():
    return Session(new_document('art_a', 'Sprite', 4, 4), identity())


def paint():
    return [dict(op='paint', layer='layer_1', points=[[0, 0], [3, 0]], color=[255, 0, 0, 255], size=1)]


def test_revision_history_replay_and_detached_checkpoints():
    s = session()
    result = s.transact(identity(), 0, 'stroke_1', paint())
    assert result['revision'] == 1
    assert s.transact(identity(), 0, 'stroke_1', paint()) == result
    before = s.checkpoint()
    with pytest.raises(AppError): s.transact(identity(), 0, 'stroke_1', [])
    with pytest.raises(AppError): s.transact(identity(), 0, 'stroke_2', paint())
    assert s.checkpoint() == before
    s.history(identity(), 1, 'undo_1', 'undo')
    assert s.document['revision'] == 2
    assert decode_pixels(s.document['layers'][0]['pixels'], 4, 4) == bytes(64)
    s = restore(s.checkpoint())
    s.history(identity(), 2, 'redo_1', 'redo')
    assert s.document['revision'] == 3
    assert decode_pixels(s.document['layers'][0]['pixels'], 4, 4)[:16] == bytes([255, 0, 0, 255])*4
    cp = s.checkpoint(); cp['document']['name'] = 'outside'
    assert s.document['name'] == 'Sprite'


def test_foreign_closed_and_expired_requests_cannot_write():
    s = session()
    for i in range(260): s.transact(identity(), i, 'r_'+str(i), [dict(op='document_set', name=str(i))])
    before = s.checkpoint()
    assert len(before['undo']) == 32
    with pytest.raises(AppError): s.transact(identity(), 260, 'r_0', paint())
    with pytest.raises(AppError): s.transact(dict(identity(), chat_id='other'), 260, 'fresh', paint())
    assert s.checkpoint() == before
    s.closed = True
    with pytest.raises(AppError): s.transact(identity(), 260, 'fresh', paint())


def context(tmp_path):
    root = tmp_path/'game'; root.mkdir(exist_ok=True)
    (root/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = dict(graphics_store=ModelingStore(str(tmp_path/'private'), str(root), namespace='graphics'),
                 graphics_manual=ModelingManual(str(root), feature='graphics', label='Графика'))
    return SimpleNamespace(port=lambda name: ports[name]), ports


def invoke(ctx, authority, args):
    with authority.grant(): return call('graphics_workspace', args, ctx)


def test_native_authority_recovery_revision_and_project_isolation(tmp_path):
    ctx, ports = context(tmp_path)
    authority = ports['graphics_manual']
    create = dict(action='new', request_id='new_1', chat_id='chat', name='Sprite', width=4, height=4)
    with pytest.raises(AppError): call('graphics_workspace', create, ctx)
    state = invoke(ctx, authority, create)
    assert invoke(ctx, authority, create) == state
    args = dict(action='batch', identity=state['identity'], expected_revision=0,
                request_id='paint_1', operations=paint())
    edited = invoke(ctx, authority, args)
    assert edited['revision'] == 1 and edited['dirty']
    assert invoke(ctx, authority, args) == edited
    with pytest.raises(AppError): invoke(ctx, authority, dict(args, request_id='stale'))
    old_identity = deepcopy(state['identity'])
    recovered = invoke(ctx, authority, dict(action='reopen', identity=old_identity,
        expected_revision=1, request_id='recover_1'))
    assert recovered['identity']['session_id'] != old_identity['session_id']
    with pytest.raises(AppError): invoke(ctx, authority, dict(action='read', identity=old_identity))
    assert invoke(ctx, authority, dict(action='read', identity=recovered['identity']))['document']['revision'] == 1
    other = ModelingStore(str(tmp_path/'private'), str(tmp_path/'other'), namespace='graphics')
    modeling = ModelingStore(str(tmp_path/'private'), str(tmp_path/'game'))
    assert not other.ids() and not modeling.ids()
    assert ports['graphics_store'].ids()


def test_failed_batch_and_unsaved_close_leave_durable_checkpoint_unchanged(tmp_path):
    ctx, ports = context(tmp_path); authority = ports['graphics_manual']; store = ports['graphics_store']
    state = invoke(ctx, authority, dict(action='new', request_id='new', chat_id='chat', name='Art', width=4, height=4))
    identity_ = state['identity']
    args = dict(action='batch', identity=identity_, expected_revision=0, request_id='paint', operations=paint())
    invoke(ctx, authority, args)
    before = store.load(identity_['document_id'])
    with pytest.raises(AppError): invoke(ctx, authority, dict(args, expected_revision=1, request_id='bad',
        operations=paint()+[dict(op='unknown')]))
    with pytest.raises(AppError): invoke(ctx, authority, dict(action='close', identity=identity_,
        expected_revision=1, request_id='close', discard=False))
    assert store.load(identity_['document_id']) == before
    closed = invoke(ctx, authority, dict(action='close', identity=identity_, expected_revision=1,
        request_id='close', discard=True))
    assert closed['closed']
