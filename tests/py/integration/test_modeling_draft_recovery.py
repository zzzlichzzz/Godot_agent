"""Interrupted private checkpoints and human decisions, not file rollback."""
from copy import deepcopy
import pytest
from tests.py.integration.test_modeling_ai import assembled_ai,approved_scope,call


def proposal(tmp_path):
    agent,ports=assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        made=agent.call('modeling_workspace',dict(action='new',request_id='new',chat_id='chat',name='Chest'))['result']
    identity=made['identity'];scope=approved_scope(agent,ports,identity)
    for command,extra in [('draft_create',dict(expected_revision=0)),('draft_batch',dict(expected_revision=0,
        operations=[dict(op='add',type='box',id='b')]))]:
        call(agent,ports['modeling_ai_authority'],'modeling_ai',dict(command=command,identity=identity,
            draft_id='proposal',request_id=command,**extra),scope)
    return agent,ports,identity,scope


def test_decision_retry_after_working_commit_before_draft_receipt_is_one_undo(tmp_path,monkeypatch):
    agent,ports,identity,_=proposal(tmp_path);drafts=ports['modeling_drafts'];save=drafts.save
    def interrupted(*args):raise OSError('interrupted before decision record')
    monkeypatch.setattr(drafts,'save',interrupted)
    args=dict(action='draft_accept',identity=identity,expected_revision=0,request_id='accept',draft_id='proposal')
    with ports['modeling_manual'].grant():first=agent.call('modeling_workspace',args)
    assert first['kind']=='internal'
    monkeypatch.setattr(drafts,'save',save)
    with ports['modeling_manual'].grant():
        accepted=agent.call('modeling_workspace',args)
        replay=agent.call('modeling_workspace',args)
        undone=agent.call('modeling_workspace',dict(action='undo',identity=identity,expected_revision=1,request_id='undo'))
    assert accepted['ok'] and accepted==replay
    assert undone['result']['summary']['revision']==2 and undone['result']['summary']['parts']==0


def test_draft_intent_recovers_before_returning_checkpoint(tmp_path,monkeypatch):
    agent,ports,identity,_=proposal(tmp_path);store=ports['modeling_store'];drafts=ports['modeling_drafts']
    before=drafts.load('proposal');after=dict(before,updated_at=12345)
    atomic=store._atomic
    def interrupt(path,payload):
        if path.endswith('proposal.json'):raise OSError('power loss after intent')
        return atomic(path,payload)
    with store.locked(),monkeypatch.context() as patch:
        patch.setattr(store,'_atomic',interrupt)
        with pytest.raises(OSError):drafts.save('proposal',store.digest(before),after)
    with store.locked():assert drafts.load('proposal')==after


def test_retention_never_deletes_open_drafts_or_foreign_files(tmp_path):
    _,ports,_,_=proposal(tmp_path);store=ports['modeling_store'];drafts=ports['modeling_drafts']
    with store.locked():
        before=drafts.load('proposal');old=dict(deepcopy(before),status='accepted',updated_at=1)
        drafts.save('completed',None,old)
        import pathlib
        foreign=pathlib.Path(drafts.root)/'foreign.txt';foreign.write_bytes(b'preserve')
        drafts.prune_completed(now=8*86400)
        assert drafts.load('completed') is None and drafts.load('proposal')==before
        assert foreign.read_bytes()==b'preserve'


def test_explicit_chat_binding_invalidates_old_session_and_preserves_geometry(tmp_path):
    agent,ports,identity,_=proposal(tmp_path)
    args=dict(action='bind_chat',identity=identity,expected_revision=0,request_id='bind',chat_id='other_chat')
    with ports['modeling_manual'].grant():
        bound=agent.call('modeling_workspace',args);replay=agent.call('modeling_workspace',args)
        old=agent.call('modeling_workspace',dict(action='state',identity=identity))
        new=agent.call('modeling_workspace',dict(action='state',identity=bound['result']['identity']))
    assert bound==replay and new['ok'] and new['result']['summary']['revision']==0
    assert old['kind']=='conflict' and bound['result']['identity']['chat_id']=='other_chat'
