"""Crash-boundary regressions for common working-model completion, not live acceptance."""
from copy import deepcopy
import pytest
from .test_modeling_draft_recovery import proposal
from .test_modeling_mcp import setup,permit,ai,manual,connection


def offered(agent,ports,scope,request_id='finish'):
    authority=ports['modeling_ai_authority']
    with authority.approve(scope),authority.grant(scope['context']['identity']['chat_id']):
        return agent.call('modeling_ai',dict(command='draft_offer',identity=scope['context']['identity'],
            draft_id=scope['draft_id'],request_id=request_id))


@pytest.mark.parametrize('boundary',['reservation','draft_receipt'])
def test_completion_interruption_retry_preserves_later_edits_and_one_undo(tmp_path,monkeypatch,boundary):
    agent,ports,identity,scope=proposal(tmp_path)
    drafts,store=ports['modeling_drafts'],ports['modeling_store']
    save=drafts.save
    def interrupt(id,before,value):
        if ((boundary=='reservation' and 'completion_request' in value) or
                (boundary=='draft_receipt' and value['status']=='accepted')):
            raise OSError('simulated interruption at '+boundary)
        return save(id,before,value)
    with monkeypatch.context() as patch:
        patch.setattr(drafts,'save',interrupt)
        first=offered(agent,ports,scope)
    assert first['kind']=='internal',first
    state=store.load(identity['model_id'])
    assert len(state['session']['undo'])==(0 if boundary=='reservation' else 1)
    if boundary=='draft_receipt':
        manual(agent,ports,action='batch',identity=identity,expected_revision=1,
            request_id='human',operations=[dict(op='set',id='b',changes=dict(name='Human after AI'))])
        # Emulate a subsequently clean persisted checkpoint, not a file-publication acceptance.
        with store.locked():
            before=store.load(identity['model_id']);clean=dict(before,dirty=False)
            store.save(identity['model_id'],store.digest(before),clean)
        later=deepcopy(store.load(identity['model_id']))
    applied=offered(agent,ports,scope)
    assert applied['ok'] and applied['result']['state']=='APPLIED',applied
    assert offered(agent,ports,scope)==applied
    after=store.load(identity['model_id'])
    if boundary=='draft_receipt':assert after==later
    else:assert len(after['session']['undo'])==1
    assert offered(agent,ports,scope,'different-finish')['kind']=='conflict'


def test_manual_edit_before_completion_is_never_overwritten(tmp_path):
    agent,ports,identity,scope=proposal(tmp_path)
    manual(agent,ports,action='batch',identity=identity,expected_revision=0,
        request_id='human',operations=[dict(op='add',type='box',id='human')])
    before=deepcopy(ports['modeling_store'].load(identity['model_id']))
    result=offered(agent,ports,scope)
    assert result['kind']=='stale_plan'
    assert ports['modeling_store'].load(identity['model_id'])==before
    assert 'completion_request' not in ports['modeling_drafts'].load('proposal')


def test_cancel_after_reservation_cannot_apply(tmp_path,monkeypatch):
    agent,ports,identity,scope=proposal(tmp_path)
    drafts=ports['modeling_drafts'];save=drafts.save;cancelled=[False]
    def reserve_then_cancel(id,before,value):
        save(id,before,value)
        if 'completion_request' in value:cancelled[0]=True
    authority=ports['modeling_ai_authority']
    with monkeypatch.context() as patch,authority.approve(scope,cancelled=lambda:cancelled[0]),authority.grant(identity['chat_id']):
        patch.setattr(drafts,'save',reserve_then_cancel)
        result=agent.call('modeling_ai',dict(command='draft_offer',identity=identity,draft_id='proposal',request_id='finish'))
    assert result['kind']=='conflict'
    assert ports['modeling_store'].load(identity['model_id'])['session']['undo']==[]


def test_mcp_completion_receipt_loss_replays_after_manual_edit_without_new_effect(tmp_path,monkeypatch):
    agent,ports,identity,server,bridge=setup(tmp_path)
    try:
        scope=permit(agent,ports,server,identity)
        assert ai(server,scope,'draft_create','create',expected_revision=0)['ok']
        assert ai(server,scope,'draft_batch','part',expected_revision=0,
            operations=[dict(op='add',type='box',id='part')])['ok']
        links=ports['modeling_links'];save=links.save
        def lose_response(id,before,row):
            if row['grant'] and row['grant']['status']=='offered':raise OSError('lost MCP completion receipt')
            return save(id,before,row)
        with monkeypatch.context() as patch:
            patch.setattr(links,'save',lose_response)
            assert ai(server,scope,'draft_offer','finish')['kind']=='internal'
        manual(agent,ports,action='batch',identity=identity,expected_revision=1,
            request_id='human',operations=[dict(op='set',id='part',changes=dict(name='Keep manual'))])
        before=deepcopy(ports['modeling_store'].load(identity['model_id']))
        result=ai(server,scope,'draft_offer','finish')
        assert result['ok'] and result['result']['state']=='APPLIED',result
        assert ai(server,scope,'draft_offer','finish')==result
        assert connection(server)['consent']=='applied'
        assert ports['modeling_store'].load(identity['model_id'])==before
        assert len(before['session']['undo'])==2
    finally:bridge.close()
