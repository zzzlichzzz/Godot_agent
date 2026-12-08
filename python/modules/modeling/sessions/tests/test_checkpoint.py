import pytest
from python.kernel.errors import AppError
from python.modules.modeling.sessions.app import ModelingSessions
from .support import FakeDocumentCore


def session():
    c = ModelingSessions.compose(FakeDocumentCore())
    return c, c.session(c.new('model','Chest'), dict(project_id='project',chat_id='chat',
                                                     session_id='session',model_id='model'))


def test_checkpoint_roundtrip_keeps_history_and_original_receipts():
    core, s = session()
    first = s.transact(s.identity, 0, 'first', [dict(op='rename',name='Renamed')])
    s.history(s.identity, 1, 'undo', 'undo')
    restored = core.restore(core.checkpoint(s))
    assert restored.document['name']=='Chest'
    assert restored.transact(restored.identity,0,'first',[dict(op='rename',name='Renamed')])==first
    restored.history(restored.identity,2,'redo','redo')
    assert restored.document['name']=='Renamed'
    assert restored.document['revision']==3


@pytest.mark.parametrize('field,value', [('version',2),('closed',1),('expired','bad'),
                                      ('undo',[{}]),('receipts',[['id',['bad',{}]]])])
def test_corrupt_checkpoint_never_becomes_an_empty_document(field,value):
    core, s = session()
    cp = core.checkpoint(s)
    cp[field] = value
    with pytest.raises(AppError):
        core.restore(cp)


def test_reopen_changes_session_identity_but_preserves_model_history():
    core, s = session()
    s.transact(s.identity,0,'r',[dict(op='rename',name='Changed')])
    reopened = core.reopen(core.checkpoint(s),'fresh')
    assert reopened.identity==dict(s.identity,session_id='fresh')
    assert reopened.document==s.document
    reopened.history(reopened.identity,1,'undo','undo')
    assert reopened.document['name']=='Chest'
    with pytest.raises(AppError):
        reopened.transact(s.identity,2,'foreign',[dict(op='rename',name='No')])
