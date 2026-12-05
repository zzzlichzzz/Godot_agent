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


def approved_scope(agent,ports,identity,ids=(),draft_id='proposal',revision=0,fields=None):
    with ports['modeling_manual'].grant():
        result=agent.call('modeling_workspace',dict(action='ai_context',identity=identity,
            expected_revision=revision,ids=list(ids),fields=fields or
            ['id','name','type','position','basis','geometry','parent','pivot','material']))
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


def test_pair_feedback_honours_approved_fields_in_diagnostics_and_completion(tmp_path):
    agent,ports=assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        created=agent.call('modeling_workspace',dict(action='new',request_id='new',
            chat_id='chat',name='Field consent'))
        identity=created['result']['identity']
        seeded=agent.call('modeling_workspace',dict(action='batch',identity=identity,
            expected_revision=0,request_id='seed',operations=[dict(op='add',type='box',
            id=id,name='NOT_APPROVED_'+id) for id in ('a','b','private')]))
    assert seeded['ok'],seeded
    scope=approved_scope(agent,ports,identity,ids=['a','b'],revision=1,fields=['id'])
    authority=ports['modeling_ai_authority']
    call(agent,authority,'modeling_ai',dict(command='draft_create',identity=identity,
        draft_id='proposal',request_id='create',expected_revision=1),scope)
    for command in ('draft_diagnostics','draft_offer'):
        result=call(agent,authority,'modeling_ai',dict(command=command,identity=identity,
            draft_id='proposal',request_id=command),scope)
        report=result['diagnostics']
        assert report['omitted_issues']==2
        assert 'NOT_APPROVED_' not in str(report) and 'private' not in str(report)
        issue=report['issues'][0]
        assert {issue['element_id'],issue['other_element_id']}=={'a','b'}
        assert not {'name','other_name','point','normal','triangle','other_triangle',
                    'overlap_area','face','other_face','face_space','coordinate_space'} & issue.keys()


def test_provider_draft_tool_never_has_scope_without_provider_loop(tmp_path):
    agent, ports = assembled_ai(tmp_path)
    result = agent.call('modeling_ai', dict(command='draft_read',identity={
        'project_id':ports['modeling_store'].project_id,'chat_id':'chat',
        'session_id':'s','model_id':'m'},draft_id='proposal',request_id='read'))
    assert result['kind']=='unavailable'


def test_draft_batch_immediately_reports_overlapping_parts_without_repair(tmp_path):
    agent, ports = assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        created=agent.call('modeling_workspace',dict(action='new',request_id='new',
            chat_id='chat',name='Overlap test'))
    assert created['ok'],created
    identity=created['result']['identity']
    authority=ports['modeling_ai_authority']
    scope=approved_scope(agent,ports,identity,draft_id='overlap')
    call(agent,authority,'modeling_ai',dict(command='draft_create',identity=identity,
        draft_id='overlap',request_id='create',expected_revision=0),scope)
    batch=call(agent,authority,'modeling_ai',dict(command='draft_batch',identity=identity,
        draft_id='overlap',request_id='overlap-batch',expected_revision=0,operations=[
            dict(op='add',id='part_a',type='box',name='Base'),
            dict(op='add',id='part_b',type='box',name='Decoration')]),scope)

    overlap=next(issue for issue in batch['diagnostics']['issues']
                 if issue['code']=='coplanar_surface_overlap')
    assert {overlap['element_id'],overlap['other_element_id']}=={'part_a','part_b'}
    assert overlap['repair_applied'] is False
    assert overlap['face']==overlap['other_face']=='left/-X'
    assert overlap['face_space']=='element' and overlap['coordinate_space']=='world'
    assert 'Changing texture alone' in overlap['hint']
    assert batch['diagnostics']['valid'] is True
    assert batch['summary']['elements']==2

    offered=call(agent,authority,'modeling_ai',dict(command='draft_offer',identity=identity,
        draft_id='overlap',request_id='offer-overlap'),scope)
    completion_issue=next(issue for issue in offered['diagnostics']['issues']
                         if issue['code']=='coplanar_surface_overlap')
    assert offered['state']=='APPLIED'
    assert {completion_issue['element_id'],completion_issue['other_element_id']}=={'part_a','part_b'}
    assert completion_issue['face']=='left/-X' and completion_issue['coordinate_space']=='world'
    with ports['modeling_manual'].grant():
        state=agent.call('modeling_workspace',dict(action='state',identity=identity))
    assert state['ok'] and state['result']['summary']['elements']==2
    with ports['modeling_manual'].grant():
        undone=agent.call('modeling_workspace',dict(action='undo',identity=identity,
            expected_revision=1,request_id='undo-overlap'))
    assert undone['ok'] and undone['result']['summary']['elements']==0


def test_published_hinge_recipe_executes_through_scoped_dispatcher_without_extra_diagnostics(tmp_path):
    import json
    import pytest
    agent,ports=assembled_ai(tmp_path)
    text=ports['modeling_skill'].load(['feedback'])['text']
    def recipe(label):
        return json.loads(next(line.removeprefix(label) for line in text.splitlines()
                               if line.startswith(label)))
    with ports['modeling_manual'].grant():
        made=agent.call('modeling_workspace',dict(action='new',request_id='new',
            chat_id='chat',name='Hinge recipe'))
    assert made['ok'],made
    identity=made['result']['identity']
    authority=ports['modeling_ai_authority']
    scope=approved_scope(agent,ports,identity)
    common=dict(identity=identity,draft_id='proposal')
    call(agent,authority,'modeling_ai',dict(common,command='draft_create',
        request_id='create',expected_revision=0),scope)
    setup=recipe('Hinge setup: ')
    assert setup[0]['id']=='lid' and setup[0]['type']=='group'
    assert {row['id'] for row in setup if row.get('parent')=='lid'}=={'lid_panel','lid_band'}
    frames=[]
    for revision,label in enumerate(('Hinge setup: ','Hinge open: ','Hinge close: ')):
        operations=recipe(label)
        batch=call(agent,authority,'modeling_ai',dict(common,command='draft_batch',
            request_id='recipe'+str(revision),expected_revision=revision,
            operations=operations if isinstance(operations,list) else [operations]),scope)
        assert batch['diagnostics']['issues']==[]
        if revision:
            assert batch['receipt']['affected_ids']==['lid']
        result=call(agent,authority,'modeling_ai',dict(common,command='draft_read',
            request_id='children'+str(revision),query=dict(ids=['lid','lid_panel','lid_band'],
            fields=['id','parent','position','basis','pivot'],limit=3)),scope)
        frames.append({row['id']:row for row in result['items']})
    def center(frame,child):
        offset=[child['position'][i]-frame['pivot'][i] for i in range(3)]
        return [frame['position'][i]+sum(frame['basis'][j*3+i]*offset[j] for j in range(3))
                for i in range(3)]
    for child in ('lid_panel','lid_band'):
        assert frames[0][child]==frames[1][child]==frames[2][child]
        closed=center(frames[0]['lid'],frames[0][child])
        assert center(frames[1]['lid'],frames[1][child])!=pytest.approx(closed)
        assert center(frames[2]['lid'],frames[2][child])==pytest.approx(closed,abs=1e-14)
    read=call(agent,authority,'modeling_ai',dict(common,command='draft_read',
        request_id='final-frame',query=recipe('Narrow hinge read: ')),scope)
    assert len(read['items'])==1
    assert read['items'][0]['position']==pytest.approx([0,.7,.4])
    assert read['items'][0]['basis']==pytest.approx([1,0,0,0,1,0,0,0,1],abs=1e-14)
