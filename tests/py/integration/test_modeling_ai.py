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


def test_draft_read_topology_requires_explicit_approved_mesh_query_shape(tmp_path):
    agent,ports=assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        created=agent.call('modeling_workspace',dict(action='new',request_id='new',
            chat_id='chat',name='Scoped topology'))
        identity=created['result']['identity']
        seeded=agent.call('modeling_workspace',dict(action='batch',identity=identity,
            expected_revision=0,request_id='seed',operations=[
                dict(op='upgrade_schema',version=5),
                dict(op='add',id='mesh',type='mesh',geometry={
                    'vertices':[dict(id=f'v{i}',position=p) for i,p in enumerate(
                        ([0,0,0],[1,0,0],[0,0,1]))],
                    'faces':[dict(id='face',material='default',uv_island='island',corners=[
                        dict(id=f'c{i}',vertex=f'v{i}',uv=uv) for i,uv in enumerate(([0,0],[1,0],[0,1]))])],
                    'uv_islands':[dict(id='island',faces=['face'])]})]))
    assert seeded['ok'],seeded
    authority=ports['modeling_ai_authority']
    scope=approved_scope(agent,ports,identity,ids=['mesh'],draft_id='topology',revision=1,fields=['geometry'])
    call(agent,authority,'modeling_ai',dict(command='draft_create',identity=identity,
        draft_id='topology',request_id='create',expected_revision=1),scope)

    read=call(agent,authority,'modeling_ai',dict(command='draft_read',identity=identity,
        draft_id='topology',request_id='read-vertices',query=dict(view='topology',ids=['mesh'],
        component='vertices',offset=0,limit=2)),scope)
    assert [row['id'] for row in read['items']]==['v0','v1']
    assert read['revision']==1 and read['next_offset']==2

    invalid_queries=(
        dict(view='topology',component='vertices'),
        dict(view='topology',ids=['mesh'],component='vertices',fields=['id']),
        dict(ids=['mesh'],component='vertices',fields=['geometry']),
        dict(view='elements',ids=['mesh'],fields=['id','geometry']),
    )
    for index,query in enumerate(invalid_queries):
        with authority.approve(scope),authority.grant('chat'):
            refused=agent.call('modeling_ai',dict(command='draft_read',identity=identity,
                draft_id='topology',request_id=f'refused-{index}',query=query))
        assert not refused['ok']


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
    assert next(row for row in setup if row.get('id')=='lid')['type']=='group'
    assert {row['id'] for row in setup if row.get('parent')=='lid'}=={'lid_panel','lid_band'}
    frames=[]
    for revision,label in enumerate(('Hinge setup: ','Hinge open preview: ','Hinge close preview: ')):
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


def test_scoped_ai_batch_can_inset_authored_mesh_and_read_its_bounded_faces(tmp_path):
    agent,ports=assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        created=agent.call('modeling_workspace',dict(action='new',request_id='new',
            chat_id='chat',name='Inset mesh'))
    assert created['ok'],created
    identity=created['result']['identity']
    authority=ports['modeling_ai_authority']
    scope=approved_scope(agent,ports,identity)
    common=dict(identity=identity,draft_id='proposal')
    call(agent,authority,'modeling_ai',dict(common,command='draft_create',
        request_id='create',expected_revision=0),scope)
    geometry=dict(vertices=[dict(id='v0',position=[0,0,0]),dict(id='v1',position=[2,0,0]),
        dict(id='v2',position=[2,0,2]),dict(id='v3',position=[0,0,2])],
        faces=[dict(id='panel_face',material='default',uv_island='panel_uv',corners=[
            dict(id='c0',vertex='v0',uv=[0,0]),dict(id='c1',vertex='v1',uv=[1,0]),
            dict(id='c2',vertex='v2',uv=[1,1]),dict(id='c3',vertex='v3',uv=[0,1])])],
        uv_islands=[dict(id='panel_uv',faces=['panel_face'])])
    batch=call(agent,authority,'modeling_ai',dict(common,command='draft_batch',
        request_id='author-and-inset',expected_revision=0,operations=[
            dict(op='upgrade_schema',version=5),
            dict(op='add',id='panel',type='mesh',geometry=geometry),
            dict(op='mesh_inset',id='panel',face_id='panel_face',distance=.2)]),scope)
    assert batch['diagnostics']['issues']==[]
    assert batch['receipt']['affected_ids']==['panel']
    faces=call(agent,authority,'modeling_ai',dict(common,command='draft_read',
        request_id='read-inset-faces',query=dict(view='topology',ids=['panel'],
        component='faces',offset=0,limit=100)),scope)
    assert faces['total']==5
    assert 'panel_face' in {row['id'] for row in faces['items']}


def test_asset_intent_roundtrips_and_refuses_primitive_mesh_first_completion(tmp_path):
    agent,ports=assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        made=agent.call('modeling_workspace',dict(action='new',request_id='new',
            chat_id='chat',name='Intent contract'))
    assert made['ok'],made
    identity=made['result']['identity']
    authority=ports['modeling_ai_authority']
    scope=approved_scope(agent,ports,identity,draft_id='intent')
    intent={'version':1,'name':'Arcade cabinet','representation':'indexed_mesh',
        'triangle_budget':2400,'parts':[{'id':'body','role':'fixed',
        'representation':'indexed_mesh'}],'materials':[],'textures':[],'animations':[]}
    created=call(agent,authority,'modeling_ai',dict(command='draft_create',identity=identity,
        draft_id='intent',request_id='create',expected_revision=0,asset_intent=intent),scope)
    assert created['asset_intent']==intent
    call(agent,authority,'modeling_ai',dict(command='draft_batch',identity=identity,
        draft_id='intent',request_id='add-primitive',expected_revision=0,
        operations=[dict(op='add',type='box',id='body')]),scope)
    with authority.approve(scope),authority.grant('chat'):
        extra_offer_field=agent.call('modeling_ai',dict(command='draft_offer',identity=identity,
            draft_id='intent',request_id='extra-offer-field',asset_intent=intent))
        extra_reject_field=agent.call('modeling_ai',dict(command='draft_reject',identity=identity,
            draft_id='intent',request_id='extra-reject-field',asset_intent=intent))
    assert not extra_offer_field['ok'] and extra_offer_field['kind']=='invalid_input'
    assert not extra_reject_field['ok'] and extra_reject_field['kind']=='invalid_input'
    with authority.approve(scope),authority.grant('chat'):
        refused=agent.call('modeling_ai',dict(command='draft_offer',identity=identity,
            draft_id='intent',request_id='offer'))
    assert not refused['ok'] and refused['kind']=='unavailable'
    draft=call(agent,authority,'modeling_ai',dict(command='draft_diagnostics',identity=identity,
        draft_id='intent',request_id='still-open'),scope)
    assert draft['state']=='DRAFT' and draft['asset_intent']==intent
    with ports['modeling_manual'].grant():
        state=agent.call('modeling_workspace',dict(action='state',identity=identity))
    assert state['ok'] and state['result']['summary']['elements']==0


def test_asset_intent_does_not_claim_animation_or_exceeding_triangle_budget(tmp_path):
    agent,ports=assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        made=agent.call('modeling_workspace',dict(action='new',request_id='new',
            chat_id='chat',name='Intent limits'))
    assert made['ok'],made
    identity=made['result']['identity']
    authority=ports['modeling_ai_authority']
    scope=approved_scope(agent,ports,identity,draft_id='animated')
    animated={'version':1,'name':'Arcade controls','representation':'indexed_mesh',
        'triangle_budget':20,'parts':[{'id':'button','role':'moving',
        'representation':'indexed_mesh'}],'materials':[],'textures':[],
        'animations':[{'id':'button_press','part_ids':['button'],'kind':'button_press',
                       'duration_seconds':0.12}]}
    call(agent,authority,'modeling_ai',dict(command='draft_create',identity=identity,
        draft_id='animated',request_id='create-animation',expected_revision=0,
        asset_intent=animated),scope)
    with authority.approve(scope),authority.grant('chat'):
        refused=agent.call('modeling_ai',dict(command='draft_offer',identity=identity,
            draft_id='animated',request_id='offer-animation'))
    assert not refused['ok'] and refused['kind']=='unavailable'

    with ports['modeling_manual'].grant():
        other=agent.call('modeling_workspace',dict(action='new',request_id='other-new',
            chat_id='other-chat',name='Other identity'))
    assert other['ok'],other
    other_identity=other['result']['identity']
    other_scope=approved_scope(agent,ports,other_identity,draft_id='animated')
    with authority.approve(other_scope),authority.grant('other-chat'):
        cross_owner=agent.call('modeling_ai',dict(command='draft_offer',identity=other_identity,
            draft_id='animated',request_id='cross-owner-offer'))
    assert not cross_owner['ok'] and cross_owner['kind']=='not_found'

    mesh_scope=approved_scope(agent,ports,identity,draft_id='budget')
    mesh_intent={'version':1,'name':'Low-poly panel','representation':'indexed_mesh',
        'triangle_budget':1,'parts':[{'id':'panel','role':'fixed',
        'representation':'indexed_mesh'}],'materials':[],'textures':[],'animations':[]}
    call(agent,authority,'modeling_ai',dict(command='draft_create',identity=identity,
        draft_id='budget',request_id='create-budget',expected_revision=0,
        asset_intent=mesh_intent),mesh_scope)
    geometry={'vertices':[{'id':f'v{i}','position':position} for i,position in enumerate(
        ([0,0,0],[1,0,0],[1,0,1],[0,0,1]))],
        'faces':[{'id':'front','material':'default','uv_island':'front_uv','corners':[
            {'id':f'c{i}','vertex':f'v{i}','uv':uv} for i,uv in enumerate(
                ([0,0],[1,0],[1,1],[0,1]))]}],
        'uv_islands':[{'id':'front_uv','faces':['front']}]}
    call(agent,authority,'modeling_ai',dict(command='draft_batch',identity=identity,
        draft_id='budget',request_id='create-mesh',expected_revision=0,operations=[
            {'op':'upgrade_schema','version':5},{'op':'add','id':'panel','type':'mesh',
             'geometry':geometry}]),mesh_scope)
    with authority.approve(mesh_scope),authority.grant('chat'):
        refused=agent.call('modeling_ai',dict(command='draft_offer',identity=identity,
            draft_id='budget',request_id='offer-budget'))
    assert not refused['ok'] and refused['kind']=='unavailable'


def test_scoped_rigid_clip_read_and_intent_offer_require_authored_animation(tmp_path):
    agent,ports=assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        made=agent.call('modeling_workspace',dict(action='new',request_id='new',
            chat_id='animation-chat',name='Animated control'))
    assert made['ok'],made
    identity=made['result']['identity']
    authority=ports['modeling_ai_authority']
    scope=approved_scope(agent,ports,identity,draft_id='animated-control',fields=[
        'id','name','type','position','basis','geometry','parent','pivot','material','animations'])
    intent={'version':1,'name':'Animated control','representation':'explicit_primitives',
        'triangle_budget':2000,'parts':[{'id':'button','role':'moving',
        'representation':'primitive'}],'materials':[],'textures':[],
        'animations':[{'id':'button_press','part_ids':['button'],'kind':'button_press',
                       'duration_seconds':.2}]}
    call(agent,authority,'modeling_ai',dict(command='draft_create',identity=identity,
        draft_id='animated-control',request_id='create',expected_revision=0,asset_intent=intent),scope)
    clip={'id':'button_press','name':'Button press','kind':'button_press',
        'duration_seconds':.2,'loop':False,'tracks':[{'element_id':'button','keys':[
            {'time':0,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]},
            {'time':.08,'translation_delta':[0,-.06,0],'rotation_delta':[0,0,0,1]},
            {'time':.2,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]}]}]}
    call(agent,authority,'modeling_ai',dict(command='draft_batch',identity=identity,
        draft_id='animated-control',request_id='author-control',expected_revision=0,operations=[
            {'op':'upgrade_schema','version':6},
            {'op':'add','id':'button','type':'cylinder','geometry':{'radius':.04,'height':.03,'segments':12}},
            {'op':'animation_clip_set','clip':clip}]),scope)
    page=call(agent,authority,'modeling_ai',dict(command='draft_read',identity=identity,
        draft_id='animated-control',request_id='read-animation',query={
            'view':'animations','ids':['button'],'offset':0,'limit':10}),scope)
    assert page['revision']==1 and page['items']==[clip]
    offered=call(agent,authority,'modeling_ai',dict(command='draft_offer',identity=identity,
        draft_id='animated-control',request_id='offer'),scope)
    assert offered['state']=='APPLIED'
