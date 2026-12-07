"""A separate exact native decision can continue, never silently adopt, a draft."""
from copy import deepcopy
from uuid import uuid4
from tests.py.integration.test_modeling_mcp import FIELDS, ai, connection, manual, permit, setup


def prepare(agent,ports,server,identity,**extra):
    args=dict(action='mcp_prepare',identity=identity,expected_revision=0,
        connection_id=connection(server)['connection_id'],ids=[],fields=FIELDS,
        request_id=uuid4().hex,continue_previous=True)
    return manual(agent,ports,**dict(args,**extra))


def decide(agent,ports,identity,scope,approved=True):
    return manual(agent,ports,action='mcp_decision',identity=identity,
        connection_id=scope['connection_id'],ticket_id=scope['ticket_id'],approved=approved)


def expire(ports,connection_id):
    links,store=ports['modeling_links'],ports['modeling_store']
    with store.locked():
        row=links.load(connection_id)
        before=store.digest(row)
        row['grant']['expires_at']=0
        links.save(connection_id,before,row)


def seeded(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    scope=permit(agent,ports,server,identity)
    assert ai(server,scope,'draft_create','create',expected_revision=0)['ok']
    assert ai(server,scope,'draft_batch','body',expected_revision=0,
        operations=[dict(op='add',type='box',id='body')])['ok']
    return agent,ports,identity,server,bridge,scope


def test_new_native_decision_continues_same_draft_then_applies_one_undo(tmp_path):
    agent,ports,identity,server,bridge,old=seeded(tmp_path)
    try:
        drafts=ports['modeling_drafts']
        before=deepcopy(drafts.load(old['draft_id']))
        expire(ports,bridge.connection_id)
        assert not ai(server,old,'draft_diagnostics','expired')['ok']
        prepared=prepare(agent,ports,server,identity)['scope']
        assert prepared['draft_id']==old['draft_id']
        assert prepared['ticket_id']!=old['ticket_id']
        assert prepared['continuation']['revision']==1
        assert prepared['continuation']['source_digest']==ports['modeling_store'].digest(before)
        assert 'scope' not in connection(server)
        assert drafts.load(old['draft_id'])==before
        approved=decide(agent,ports,identity,prepared)
        assert approved['status']=='approved'
        rebound=drafts.load(old['draft_id'])
        assert rebound['checkpoint']==before['checkpoint']
        assert rebound['scope']==prepared
        assert set(drafts.ids())=={old['draft_id']}
        resource=connection(server)
        assert resource['scope']==prepared and resource['remaining_commands']==8
        deadline=resource['expires_at']
        assert decide(agent,ports,identity,prepared)['expires_at']==deadline
        changed=ai(server,prepared,'draft_batch','repair',expected_revision=1,
                   operations=[dict(op='add',type='box',id='button',position=[0,2,0])])
        assert changed['ok'],changed
        offered=ai(server,prepared,'draft_offer','offer')
        assert offered['ok'] and offered['result']['state']=='APPLIED',offered
        assert manual(agent,ports,action='state',identity=identity)['summary']['elements']==2
        assert manual(agent,ports,action='undo',identity=identity,expected_revision=1,
                      request_id='undo')['summary']['elements']==0
    finally:
        bridge.close()


def test_continuation_cycles_do_not_allocate_abandoned_drafts(tmp_path):
    agent,ports,identity,server,bridge,scope=seeded(tmp_path)
    try:
        for revision in range(1,5):
            expire(ports,bridge.connection_id)
            new=prepare(agent,ports,server,identity)['scope']
            assert new['draft_id']==scope['draft_id'] and new['ticket_id']!=scope['ticket_id']
            assert new['continuation']['revision']==revision
            decide(agent,ports,identity,new)
            changed=ai(server,new,'draft_batch','step'+str(revision),expected_revision=revision,
                operations=[dict(op='add',type='box',id='part'+str(revision),position=[0,revision*2,0])])
            assert changed['ok'],changed
            scope=new
        assert ports['modeling_drafts'].ids()==[scope['draft_id']]
        assert manual(agent,ports,action='state',identity=identity)['summary']['elements']==0
    finally:
        bridge.close()


def test_continuation_without_an_open_previous_draft_is_a_fresh_attempt(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    try:
        old=permit(agent,ports,server,identity)
        scope=prepare(agent,ports,server,identity)['scope']
        assert 'continuation' not in scope and scope['draft_id']!=old['draft_id']
        decide(agent,ports,identity,scope)
        assert ai(server,scope,'draft_create','create',expected_revision=0)['ok']
        assert ai(server,scope,'draft_reject','reject')['ok']
        fresh=prepare(agent,ports,server,identity)['scope']
        assert 'continuation' not in fresh and fresh['draft_id']!=scope['draft_id']
        assert ports['modeling_drafts'].load(scope['draft_id'])['status']=='rejected'
    finally:
        bridge.close()
