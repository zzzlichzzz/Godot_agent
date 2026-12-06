"""Static compilation grants no file authority and validates DTO 2 before allocation."""
import copy
import os
from pathlib import Path
import pytest
from python.kernel.errors import AppError
from python.modules.modeling.compiler.api import ModelCompiler
from python.substrate.engine.modeling_scene import ModelingScene
from tests.py.live.test_modeling_static_export import fixture
from tests.py.integration.test_modeling_workspace import assembled, invoke, new


def test_static_selection_is_native_only_and_invalid_groups_have_no_effect(tmp_path,monkeypatch):
    agent,ports=assembled(tmp_path)
    identity=new(agent,ports)['identity']
    invoke(agent,ports,action='batch',identity=identity,expected_revision=0,request_id='parts',operations=[
        dict(op='add',id='g',type='group'),dict(op='add',id='a',type='box',parent='g'),dict(op='add',id='b',type='box',parent='g')])
    calls=[]
    monkeypatch.setattr(ports['modeling_scene'],'serialize',lambda spec:calls.append(spec))
    args=dict(action='publish_prepare',identity=identity,expected_revision=1,request_id='static',path='res://static.gamodel.json',merge_groups=['g'])
    assert agent.call('modeling_workspace',args)['kind']=='unavailable'
    before=ports['journal'].plan_ids()
    for groups in [['unknown'],['a'],['g','g'],['g']*101]:
        with ports['modeling_manual'].grant():
            answer=agent.call('modeling_workspace',dict(args,merge_groups=groups))
        assert not answer['ok']
    assert calls==[] and ports['journal'].plan_ids()==before
    assert sorted(path.name for path in (tmp_path/'project').iterdir())==['project.godot']


@pytest.mark.needs_live
@pytest.mark.parametrize('corruption',['counts','groups','source_alias','repeat_source','script','transparent_surface','nonidentity','bad_index','huge_local','primitive_budget'])
def test_malformed_compilation_is_rejected_by_real_isolated_serializer(corruption):
    if not os.environ.get('GODOT_AGENT_GODOT_BIN'): pytest.skip('requires explicitly selected Godot')
    core,doc=fixture()
    spec=ModelCompiler().compile(core,doc,['body','lid'])
    row=next(row for row in spec['elements'] if row['type']=='mesh')
    surface=row['mesh']['surfaces'][0]
    if corruption=='counts': spec['optimization']['source_meshes']+=1
    elif corruption=='groups': spec['optimization']['static_groups']=['body','body']
    elif corruption=='source_alias': row['source_ids'][0]='body'
    elif corruption=='repeat_source': row['source_ids'][1]=row['source_ids'][0]
    elif corruption=='script': row['script']='res://evil.gd'
    elif corruption=='transparent_surface': surface['material']='glass'
    elif corruption=='nonidentity': row['position']=[1,0,0]
    elif corruption=='bad_index': surface['indices'][0]=len(surface['vertices'])
    elif corruption=='huge_local': surface['vertices'][0][0]=1000001
    elif corruption=='primitive_budget':
        ordinary=next(row for row in spec['elements'] if row['type']=='box')
        mesh=ordinary['mesh']
        for field in ['vertices','normals','uvs']:
            mesh[field]=[copy.deepcopy(mesh[field][0]) for _ in range(771)]
    with pytest.raises(AppError) as error: ModelingScene().serialize(spec)
    assert error.value.kind=='invalid_input'
