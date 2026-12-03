"""Real dispatcher coverage for progressive skill and isolated provider drafts."""
from python.runtime.bootstrap import build_agent, default_ports
from python.substrate.editor.modeling_ai import ModelingAIAuthority


def assembled_ai(tmp_path):
    project, state = tmp_path/'project', tmp_path/'state'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'test', state_dir=str(state))
    ports['modeling_ai_authority'] = ModelingAIAuthority()
    return build_agent(str(project), 'test', ports=ports), ports


def approved_scope(agent,ports,identity,ids=(),draft_id='proposal',revision=0):
    with ports['modeling_manual'].grant():
        result=agent.call('modeling_workspace',dict(action='ai_context',identity=identity,
            expected_revision=revision,ids=list(ids),fields=['id','name','type','position','basis','geometry','parent','pivot','material']))
    assert result['ok'],result
    return dict(ticket_id='approved_test_ticket',draft_id=draft_id,context=result['result'],
                recipient=dict(kind='test',provider='offline'))


def call(agent, authority, name, args,scope):
    with authority.approve(scope),authority.grant(scope['context']['identity']['chat_id']):
        result = agent.call(name, args)
    assert result['ok'], result
    return result['result']


def test_skill_progressive_load_and_draft_accept_is_one_working_undo(tmp_path):
    agent, ports = assembled_ai(tmp_path)
    skill = ports['modeling_skill']
    discovered = skill.discover()
    assert discovered['skill_id']=='godot-modeling'
    assert 'schema' in discovered['sections']
    loaded = skill.load(['rules','schema'])
    assert 'modeling_ai' in loaded['text'] and 'Never call file tools' in loaded['text']

    with ports['modeling_manual'].grant():
        created = agent.call('modeling_workspace',dict(action='new',request_id='new',
            chat_id='chat',name='AI chest'))
    assert created['ok'], created
    identity = created['result']['identity']
    authority = ports['modeling_ai_authority']
    scope=approved_scope(agent,ports,identity)
    draft = call(agent, authority, 'modeling_ai', dict(command='draft_create',identity=identity,
        draft_id='proposal',request_id='draft-create',expected_revision=0),scope)
    proposal = call(agent, authority, 'modeling_ai', dict(command='draft_batch',identity=identity,
        draft_id='proposal',request_id='draft-box',expected_revision=0,
        operations=[dict(op='add',id='box',type='box',name='AI box')]),scope)
    assert draft['draft_id']=='proposal' and proposal['state']=='DRAFT'
    offered=call(agent,authority,'modeling_ai',dict(command='draft_offer',identity=identity,
        draft_id='proposal',request_id='offer'),scope)
    assert offered['state']=='APPLIED'
    assert offered['receipt']['accepted_draft']=='proposal'
    with ports['modeling_manual'].grant():
        state = agent.call('modeling_workspace',dict(action='state',identity=identity))
    assert state['ok'] and state['result']['summary']['elements']==1
    with ports['modeling_manual'].grant():
        undone=agent.call('modeling_workspace',dict(action='undo',identity=identity,
            expected_revision=1,request_id='undo_proposal'))
    assert undone['ok'] and undone['result']['summary']['elements']==0


def test_provider_draft_tool_never_has_scope_without_provider_loop(tmp_path):
    agent, ports = assembled_ai(tmp_path)
    result = agent.call('modeling_ai', dict(command='draft_read',identity={
        'project_id':ports['modeling_store'].project_id,'chat_id':'chat',
        'session_id':'s','model_id':'m'},draft_id='proposal',request_id='read'))
    assert result['kind']=='unavailable'
