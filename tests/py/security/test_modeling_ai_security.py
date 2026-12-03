"""Non-read draft authority and persistence negatives (SEC-MODEL4)."""
from copy import deepcopy
import pytest
from tests.py.integration.test_modeling_ai import assembled_ai,approved_scope,call


def setup_scope(tmp_path):
    agent,ports=assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        made=agent.call('modeling_workspace',dict(action='new',request_id='new',chat_id='chat',name='Chest'))['result']
        changed=agent.call('modeling_workspace',dict(action='batch',identity=made['identity'],expected_revision=0,
            request_id='parts',operations=[dict(op='add',id='lid',type='box'),dict(op='add',id='body',type='box')]))
    assert changed['ok'],changed
    identity=made['identity'];scope=approved_scope(agent,ports,identity,['lid'],revision=1)
    args=dict(identity=identity,draft_id='proposal',request_id='create',command='draft_create',expected_revision=1)
    call(agent,ports['modeling_ai_authority'],'modeling_ai',args,scope)
    return agent,ports,scope,args


@pytest.mark.parametrize('field,value',[('draft_id','foreign'),('identity',{}),('confirmed',True)])
def test_json_cannot_widen_approved_identity_or_draft(tmp_path,field,value):
    agent,ports,scope,args=setup_scope(tmp_path)
    before=deepcopy(ports['modeling_drafts'].load('proposal'))
    with ports['modeling_ai_authority'].approve(scope),ports['modeling_ai_authority'].grant('chat'):
        result=agent.call('modeling_ai',dict(args,**{field:value}))
    assert not result['ok']
    assert ports['modeling_drafts'].load('proposal')==before


def test_selected_ids_fields_and_unselected_parts_are_enforced_at_owner(tmp_path):
    agent,ports,scope,args=setup_scope(tmp_path)
    before=deepcopy(ports['modeling_drafts'].load('proposal'))
    with ports['modeling_ai_authority'].approve(scope),ports['modeling_ai_authority'].grant('chat'):
        read=agent.call('modeling_ai',dict(command='draft_read',identity=args['identity'],draft_id='proposal',
            request_id='read',query=dict(ids=['body'],fields=['name'])))
        edit=agent.call('modeling_ai',dict(command='draft_batch',identity=args['identity'],draft_id='proposal',
            request_id='edit',expected_revision=1,operations=[dict(op='set',id='body',changes=dict(name='overwrite'))]))
    assert read['kind']=='denied' and edit['kind']=='denied'
    assert ports['modeling_drafts'].load('proposal')==before


def test_cancelled_scope_never_dispatches_or_persists(tmp_path):
    agent,ports,scope,args=setup_scope(tmp_path)
    before=deepcopy(ports['modeling_drafts'].load('proposal'))
    stopped=[False]
    with ports['modeling_ai_authority'].approve(scope,cancelled=lambda:stopped[0]),ports['modeling_ai_authority'].grant('chat'):
        stopped[0]=True
        result=agent.call('modeling_ai',args)
    assert result['kind']=='conflict'
    assert ports['modeling_drafts'].load('proposal')==before
