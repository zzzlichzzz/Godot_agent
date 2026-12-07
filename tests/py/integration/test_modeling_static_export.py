"""Opt-in static compilation; independent source/frame/material preservation."""
from copy import deepcopy
import pytest
from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore


def fixture_document():
    core = ModelingCore()
    document, _ = core.apply(core.new('static_chest'), [
        dict(op='material_add', material=dict(id='iron', name='Iron', color=[.2,.3,.4,1], metallic=.8, roughness=.4)),
        dict(op='material_add', material=dict(id='glass', name='Glass', color=[1,1,1,.4], metallic=0, roughness=.3)),
        dict(op='add', id='body', type='group', position=[3,2,1], basis=[0,0,-2,0,3,0,4,0,0]),
        dict(op='add', id='wall', type='box', parent='body', position=[.5,.4,0]),
        dict(op='add', id='strip', type='box', parent='body', material='iron', position=[-.5,.4,0], basis=[-1,0,0,.2,1,0,0,0,1]),
        dict(op='add', id='peg', type='cylinder', parent='body', geometry=dict(radius=.1,height=.3,segments=8)),
        dict(op='add', id='hidden', type='box', parent='body', visible=False),
        dict(op='add', id='glass', type='box', parent='body', material='glass'),
        dict(op='add', id='lid', type='group', parent='body', position=[0,.8,0]),
        dict(op='add', id='panel', type='box', parent='lid', geometry=dict(size=[1,.1,1])),
        dict(op='add', id='band', type='box', parent='lid', material='iron', position=[0,.1,0], geometry=dict(size=[.1,.1,1])),
        dict(op='pivot', id='lid', value=[0,-.05,.5]),
        dict(op='material_texture', id='default', texture=dict(path='res://wood.png',source=None,filter='nearest',repeat=True)),
    ], 'fixture')
    return core, document


def compiler():
    from python.modules.modeling.compiler.api import ModelCompiler
    return ModelCompiler()


def test_opt_in_static_export_preserves_source_and_nested_motion_frames():
    core, document = fixture_document()
    before = core.serialize(document)
    ordinary = core.export_spec(document)
    result = compiler().compile(core, document, ['body','lid'])
    assert result == compiler().compile(core, document, ['lid','body'])
    assert result['schema_version'] == 2
    assert result['source_sha256'] == ordinary['source_sha256']
    assert core.serialize(document) == before
    for id_ in ('body','lid','hidden','glass'):
        assert next(r for r in result['elements'] if r['id']==id_) == next(r for r in ordinary['elements'] if r['id']==id_)
    merged = [r for r in result['elements'] if r['type']=='mesh']
    assert len(merged)==2
    assert {r['parent']:set(r['source_ids']) for r in merged} == {'body':{'wall','strip','peg'}, 'lid':{'panel','band'}}
    assert result['optimization']['source_meshes']==7
    assert result['optimization']['output_meshes']==4
    assert sum(len(s['indices'])//3 for r in merged for s in r['mesh']['surfaces']) == 80
    assert compiler().compile(core, document) == ordinary


def test_compiled_attributes_equal_core_group_frame_meshes_and_material_boundaries():
    core, document = fixture_document()
    result = compiler().compile(core, document, ['body'])
    merged = next(r for r in result['elements'] if r['type']=='mesh')
    original = core.meshes(document, ['wall','strip','peg'], relative_to='body')['meshes']
    for surface in merged['mesh']['surfaces']:
        source = [r for r in original if r['material']==surface['material']]
        assert surface['vertices'] == [v for r in source for v in r['vertices']]
        assert surface['normals'] == [v for r in source for v in r['normals']]
        assert surface['uvs'] == [v for r in source for v in r['uvs']]
        offset, expected = 0, []
        for row in source:
            expected.extend(i+offset for i in row['indices']); offset += len(row['vertices'])
        assert surface['indices']==expected
    # Independent child-local expectation, not a second call to the compiler.
    wall = next(r for r in original if r['id']=='wall')
    assert min(v[0] for v in wall['vertices']) == pytest.approx(0)
    assert max(v[0] for v in wall['vertices']) == pytest.approx(1)
    assert max(v[1] for v in wall['vertices']) == pytest.approx(.9)
    assert wall['uvs'] == next(r for r in core.meshes(document,['wall'])['meshes'])['uvs']


@pytest.mark.parametrize('selection',[True, 'body', ['missing'], ['wall'], ['body','body'], ['lid','hidden']])
def test_invalid_static_selection_is_atomic(selection):
    core, document = fixture_document()
    before = deepcopy(document)
    with pytest.raises(AppError): compiler().compile(core, document, selection)
    assert document == before


def test_group_relative_mesh_read_rejects_non_group_frame_without_mutation():
    core, document = fixture_document()
    with pytest.raises(AppError): core.meshes(document,['wall'],relative_to='wall')


def test_static_publication_binds_options_preserves_source_and_rolls_back(tmp_path,monkeypatch):
    from tests.py.integration.test_modeling_workspace import assembled,invoke,new
    from base64 import b64decode
    agent,ports=assembled(tmp_path)
    identity=new(agent,ports)['identity']
    invoke(agent,ports,action='batch',identity=identity,expected_revision=0,request_id='parts',operations=[
        dict(op='add',id='body',type='group'),
        dict(op='add',id='a',type='box',parent='body'),
        dict(op='add',id='b',type='box',parent='body',position=[2,0,0])])
    document=ports['modeling_store'].load(identity['model_id'])['session']['document']
    original=ports['modeling_core'].serialize(document)
    seen=[]
    scene=b'[gd_scene format=3]\n[node name="CompiledDouble" type="Node3D"]\n'
    monkeypatch.setattr(ports['modeling_scene'],'serialize',lambda spec:(seen.append(spec) or scene))
    args=dict(action='publish_prepare',identity=identity,expected_revision=1,request_id='static',
              path='res://models/static.gamodel.json',merge_groups=['body'])
    plan=invoke(agent,ports,**args)
    assert plan['optimization']==dict(static_groups=['body'],source_meshes=2,output_meshes=1)
    recovered=invoke(agent,ports,action='publish_list',identity=identity)['items']
    assert recovered[0]['optimization']==plan['optimization']
    assert seen[0]['schema_version']==2 and len(seen)==1
    assert not (tmp_path/'project/models').exists()
    for row in plan['files']:
        page=invoke(agent,ports,action='publish_preview',identity=identity,plan_id=plan['plan_id'],
                    digest=plan['digest'],path=row['path'],side='after',offset=0,limit=32768)
        assert b64decode(page['bytes_b64'])==(original if row['path'].endswith('.gamodel.json') else scene)
    assert invoke(agent,ports,**args)==plan and len(seen)==1
    with ports['modeling_manual'].grant():
        changed=agent.call('modeling_workspace',dict(args,merge_groups=[]))
    assert not changed['ok'] and changed['kind']=='conflict' and len(seen)==1
    result=invoke(agent,ports,action='publish_confirm',identity=identity,expected_revision=1,
                  request_id='confirm',plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
    assert result['receipt']['state']=='COMMITTED'
    assert (tmp_path/'project/models/static.gamodel.json').read_bytes()==original
    assert (tmp_path/'project/models/static.tscn').read_bytes()==scene
    assert ports['modeling_store'].load(identity['model_id'])['session']['document']==document
    rolled=invoke(agent,ports,action='publish_rollback',identity=identity,expected_revision=1,
                  request_id='rollback',plan_id=plan['plan_id'],digest=plan['digest'])
    assert rolled['receipt']['state']=='ROLLED_BACK' and not (tmp_path/'project/models').exists()


def test_group_named_world_is_not_confused_with_coordinate_sentinel():
    from python.modules.modeling.compiler.api import ModelCompiler
    core=ModelingCore()
    document,_=core.apply(core.new('reserved_world'),[
        dict(op='add',id='world',type='group',position=[10,0,0]),
        dict(op='add',id='a',type='box',parent='world',position=[1,0,0]),
        dict(op='add',id='b',type='box',parent='world',position=[2,0,0])],'fixture')
    output=ModelCompiler().compile(core,document,['world'])
    mesh=next(row['mesh'] for row in output['elements'] if row['type']=='mesh')
    vertices=[point for surface in mesh['surfaces'] for point in surface['vertices']]
    assert min(point[0] for point in vertices)==.5
    assert max(point[0] for point in vertices)==2.5
    # Existing default/world reads must remain world-relative.
    assert min(point[0] for point in core.meshes(document,['a'])['meshes'][0]['vertices'])==10.5


def test_static_choices_are_authoritative_and_refusal_addresses_the_group():
    core, document = fixture_document()
    document,_=core.apply(document,[dict(op='add',id='solo',type='group'),
        dict(op='add',id='only',type='box',parent='solo')],'single')
    before=core.serialize(document)
    rows={row['id']:row for row in compiler().choices(core,document)}
    assert rows['body']['eligible_parts']==3 and rows['body']['eligible']
    assert rows['lid']['eligible_parts']==2 and rows['lid']['eligible']
    assert rows['solo']['eligible_parts']==1 and not rows['solo']['eligible']
    assert rows['solo']['reason']
    with pytest.raises(AppError,match='solo'):
        compiler().groups(core,document,['body','solo'])
    assert core.serialize(document)==before


def test_static_recovery_is_view_only_and_reprepare_uses_new_immutable_plan(tmp_path,monkeypatch):
    from tests.py.integration.test_modeling_workspace import assembled,invoke,new
    agent,ports=assembled(tmp_path)
    identity=new(agent,ports)['identity']
    invoke(agent,ports,action='batch',identity=identity,expected_revision=0,request_id='parts',operations=[
        dict(op='add',id='world',type='group'),dict(op='add',id='a',type='box',parent='world'),
        dict(op='add',id='b',type='box',parent='world')])
    seen=[]
    monkeypatch.setattr(ports['modeling_scene'],'serialize',lambda spec:(seen.append(spec) or b'[gd_scene format=3]\n[node name="Double" type="Node3D"]\n'))
    options=invoke(agent,ports,action='publish_groups',identity=identity)
    assert options['revision']==1 and options['items'][0]['eligible_parts']==2
    args=dict(action='publish_prepare',identity=identity,expected_revision=1,request_id='static',
        path='res://models/static.gamodel.json',merge_groups=['world'])
    first=invoke(agent,ports,**args)
    assert invoke(agent,ports,action='publish_list',identity=identity)['items'][0]['confirmation_available']
    current=invoke(agent,ports,action='reopen',identity=identity,expected_revision=1,request_id='renew')['identity']
    record=invoke(agent,ports,action='publish_list',identity=current)['items'][0]
    assert record['state']=='PREPARED' and not record['confirmation_available']
    assert record['reprepare']==dict(path=args['path'],merge_groups=['world'])
    assert record['optimization']==first['optimization'] and len(seen)==1
    with ports['modeling_manual'].grant():
        stale=agent.call('modeling_workspace',dict(action='publish_confirm',identity=current,expected_revision=1,
            request_id='stale',plan_id=first['plan_id'],digest=first['digest'],approved=True))
    assert stale['kind']=='stale_plan' and not (tmp_path/'project/models').exists()
    fresh=invoke(agent,ports,**dict(args,identity=current,request_id='fresh',**record['reprepare']))
    assert fresh['plan_id']!=first['plan_id'] and len(seen)==2
    assert fresh['optimization']==first['optimization'] and not (tmp_path/'project/models').exists()
    invoke(agent,ports,action='publish_confirm',identity=current,expected_revision=1,request_id='apply',
        plan_id=fresh['plan_id'],digest=fresh['digest'],approved=True)
    assert (tmp_path/'project/models/static.gamodel.json').is_file()


def test_static_compiler_preserves_rigid_animation_targets_as_editable_parts():
    core = ModelingCore()
    clip = {'id':'press','name':'Press','kind':'button_press','duration_seconds':.1,'loop':False,
        'tracks':[{'element_id':'button','keys':[
            {'time':0,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]},
            {'time':.1,'translation_delta':[0,-.01,0],'rotation_delta':[0,0,0,1]}]}]}
    document, _ = core.apply(core.new('animated_compile'), [
        {'op':'upgrade_schema','version':6}, {'op':'add','id':'cabinet','type':'group'},
        {'op':'add','id':'left','type':'box','parent':'cabinet'},
        {'op':'add','id':'right','type':'box','parent':'cabinet','position':[1,0,0]},
        {'op':'add','id':'button','type':'box','parent':'cabinet','position':[0,1,0]},
        {'op':'animation_clip_set','clip':clip}], 'animated-compile')
    result = compiler().compile(core, document, ['cabinet'])
    assert result['schema_version'] == 5 and result['animations'] == [clip]
    button = next(row for row in result['elements'] if row['id']=='button')
    assert button['type'] == 'box'
    assert all('button' not in row.get('source_ids', []) for row in result['elements'])
