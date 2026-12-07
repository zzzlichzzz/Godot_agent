"""SEC-MODEL8: viewing convenience never becomes code/draft/write authority."""
import pytest
from tests.py.integration.test_modeling_publication import publication, decide
from tests.py.integration.test_modeling_preview import preview_plan
from tests.py.integration.test_modeling_workspace import invoke
from tests.py.security.test_modeling_publication_security import denied


@pytest.mark.parametrize('bad',[1,'true',{},None])
def test_preview_is_an_explicit_boolean_not_code_or_template_input(publication,tmp_path,bad):
    agent,ports,identity=publication
    before=ports['journal'].plan_ids()
    denied(agent,ports,action='publish_prepare',identity=identity,expected_revision=1,request_id='bad',
           path='res://models/m.gamodel.json',include_preview=bad)
    assert ports['journal'].plan_ids()==before and not (tmp_path/'project/models').exists()


def test_preview_option_is_bound_to_request_and_not_accepted_during_confirm(publication,tmp_path):
    agent,ports,identity=publication
    plan=preview_plan(publication)
    result=denied(agent,ports,action='publish_prepare',identity=identity,expected_revision=1,request_id='viewer',
                  path='res://models/chest/chest.gamodel.json',include_preview=False)
    assert result['kind']=='conflict'
    args=dict(action='publish_confirm',identity=identity,expected_revision=1,request_id='decision',
              plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
    assert agent.call('modeling_workspace',args)['kind']=='unavailable'
    assert denied(agent,ports,**dict(args,include_preview=True))['kind']=='invalid_input'
    assert not (tmp_path/'project/model_previews').exists()


def test_foreign_preview_edit_is_not_overwritten_on_confirm_or_rollback(publication,tmp_path):
    agent,ports,identity=publication
    plan=preview_plan(publication)
    target=tmp_path/'project/model_previews'/identity['model_id']/'preview.tscn'
    target.parent.mkdir(parents=True);target.write_bytes(b'foreign-before-confirm')
    args=dict(identity=identity,expected_revision=1,plan_id=plan['plan_id'],digest=plan['digest'])
    assert denied(agent,ports,action='publish_confirm',request_id='conflict',approved=True,**args)['kind'] in ('stale_plan','conflict')
    assert target.read_bytes()==b'foreign-before-confirm' and not (tmp_path/'project/models').exists()
    plan=preview_plan(publication,'new-viewer');decide(publication,plan)
    target.write_bytes(b'foreign-before-rollback')
    args.update(plan_id=plan['plan_id'],digest=plan['digest'])
    assert denied(agent,ports,action='publish_rollback',request_id='rollback',**args)['kind']=='conflict'
    assert target.read_bytes()==b'foreign-before-rollback'


def test_preview_refuses_template_script_path_or_scene_path_overrides(publication,tmp_path):
    agent,ports,identity=publication
    for key in ('preview_script','preview_path','preview_template','preview_scene'):
        args=dict(action='publish_prepare',identity=identity,expected_revision=1,request_id=key,
                  path='res://models/m.gamodel.json',include_preview=True)
        args[key]='res://evil.gd'
        assert denied(agent,ports,**args)['kind']=='invalid_input'
    assert not (tmp_path/'project/model_previews').exists()


def test_expired_and_stale_source_plans_never_publish_viewer(publication,tmp_path,monkeypatch):
    from python.modules.publication.files import service
    agent,ports,identity=publication
    plan=preview_plan(publication)
    created=ports['journal'].read(plan['plan_id'])[0]['detail']['created_epoch']
    with monkeypatch.context() as patch:
        patch.setattr(service.time,'time',lambda:created+901)
        result=denied(agent,ports,action='publish_confirm',identity=identity,expected_revision=1,
            request_id='expired',plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
        assert result['kind']=='not_found' and result['details']['state']=='EXPIRED'
    plan=preview_plan(publication,'fresh')
    invoke(agent,ports,action='batch',identity=identity,expected_revision=1,request_id='mutate',
           operations=[dict(op='rename',name='changed')])
    assert denied(agent,ports,action='publish_confirm',identity=identity,expected_revision=2,
        request_id='stale',plan_id=plan['plan_id'],digest=plan['digest'],approved=True)['kind']=='stale_plan'
    assert not (tmp_path/'project/model_previews').exists()


@pytest.mark.parametrize('bad',['../escape','a/b','a\\b','a"\n[node name="evil"]','', 'x'*65])
def test_preview_directory_never_interprets_model_id_as_a_path(bad):
    from python.kernel.errors import AppError
    from python.modules.modeling.workspace.preview import output
    with pytest.raises(AppError):
        output(dict(model_id=bad,name='Name',revision=0),'res://models/m.tscn')


def test_preview_name_and_validated_scene_path_are_escaped_data():
    import json
    from python.modules.modeling.workspace.preview import output
    name='Name "\\\n[node name="Injected" type="Node"]'
    scene='res://models/quoted " model.tscn'
    path,raw=output(dict(model_id='safe-id',name=name,revision=2),scene)
    text=raw.decode('utf-8')
    assert path=='res://model_previews/safe-id/preview.tscn'
    assert 'model_label = '+json.dumps(name,ensure_ascii=False) in text
    assert 'path='+json.dumps(scene,ensure_ascii=False) in text
    assert text.count('\n[node ')==6 and text.count('\n[ext_resource ')==2
    assert text.count('type="Script"')==1 and 'res://evil.gd' not in text


@pytest.mark.parametrize('uppercase',[False,True])
def test_preview_destination_cannot_replace_the_same_plan_model_scene(publication,tmp_path,monkeypatch,uppercase):
    agent,ports,identity=publication
    suffix=f"model_previews/{identity['model_id']}/preview"
    target='res://'+(suffix.upper() if uppercase else suffix)+'.gamodel.json'
    before=ports['journal'].plan_ids()
    monkeypatch.setattr(ports['modeling_scene'],'serialize',lambda _spec:pytest.fail('colliding output was serialized'))
    answer=denied(agent,ports,action='publish_prepare',identity=identity,expected_revision=1,
                  request_id='colliding',path=target,include_preview=True)
    assert answer['kind']=='invalid_input' and ports['journal'].plan_ids()==before
    assert not (tmp_path/'project/model_previews').exists()
