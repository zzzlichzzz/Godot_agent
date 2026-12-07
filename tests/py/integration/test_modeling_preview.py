"""Optional deterministic viewer is another file in the existing publication."""
from base64 import b64decode
import pytest
from tests.py.integration.test_modeling_publication import publication, prepare, decide
from tests.py.integration.test_modeling_workspace import invoke


def preview_plan(publication,request='viewer',include=True,glb=False):
    agent,ports,identity=publication
    return invoke(agent,ports,action='publish_prepare',identity=identity,expected_revision=1,
                  request_id=request,path='res://models/chest/chest.gamodel.json',include_preview=include,include_glb=glb)


def test_optional_preview_does_not_change_legacy_omission_or_explicit_opt_out(publication):
    first=prepare(publication)
    disabled=preview_plan(publication,include=False)
    assert len(first['files'])==len(disabled['files'])==2


@pytest.mark.parametrize('glb',[False,True])
def test_generated_preview_is_fully_previewed_committed_replayed_and_rolled_back(publication,tmp_path,monkeypatch,glb):
    agent,ports,identity=publication
    document=ports['modeling_store'].load(identity['model_id'])['session']['document']
    path=f"res://model_previews/{identity['model_id']}/preview.tscn"
    plan=preview_plan(publication,glb=glb)
    assert len(plan['files'])==(4 if glb else 3) and not (tmp_path/'project/model_previews').exists()
    assert any(f['path'].endswith('.glb') for f in plan['files']) is glb
    assert any(f['path']==path for f in plan['files'])
    page=invoke(agent,ports,action='publish_preview',identity=identity,plan_id=plan['plan_id'],
                digest=plan['digest'],path=path,side='after',offset=0,limit=32768)
    raw=b64decode(page['bytes_b64']);text=raw.decode('utf-8')
    assert page['next_offset'] is None
    assert 'res://models/chest/chest.tscn' in text
    assert 'res://addons/godot_agent/editor/runtime/model_preview.gd' in text
    assert 'type="Camera3D"' in text and 'type="WorldEnvironment"' in text
    assert 'script/source' not in text and 'project.godot' not in text
    monkeypatch.setattr(ports['modeling_scene'],'serialize',lambda _spec:pytest.fail('replay serialized'))
    assert preview_plan(publication,glb=glb)==plan
    receipt=decide(publication,plan)
    assert receipt['receipt']['state']=='COMMITTED'
    target=tmp_path/'project'/path[6:]
    assert target.read_bytes()==raw and len(list((tmp_path/'project').rglob('*.gd')))==0
    journal=ports['journal'].read(plan['plan_id'])
    assert journal[0]['state']=='PREPARED'
    assert any(r['state']=='USER_CONFIRMED' for r in journal)
    assert decide(publication,plan)['receipt']==receipt['receipt']
    assert ports['journal'].read(plan['plan_id'])==journal
    rolled=invoke(agent,ports,action='publish_rollback',identity=identity,expected_revision=1,
        request_id='rollback',plan_id=plan['plan_id'],digest=plan['digest'])
    assert rolled['receipt']['state']=='ROLLED_BACK'
    assert not (tmp_path/'project/model_previews').exists() and not (tmp_path/'project/models').exists()
    assert ports['modeling_store'].load(identity['model_id'])['session']['document']==document


def test_refusal_writes_nothing_and_viewer_failure_rolls_back_source_and_scene(publication,tmp_path,monkeypatch):
    agent,ports,_=publication
    plan=preview_plan(publication)
    assert decide(publication,plan,False)['receipt']['state']=='REJECTED'
    assert not (tmp_path/'project/models').exists() and not (tmp_path/'project/model_previews').exists()
    plan=preview_plan(publication,'failure')
    original=ports['writer'].create
    def fail_viewer(rel,raw):
        if rel.startswith('model_previews/'):
            assert any(r['state']=='EFFECT_INTENT' and r.get('target')=='res://'+rel
                       for r in ports['journal'].read(plan['plan_id']))
            raise OSError('injected preview publication failure')
        return original(rel,raw)
    monkeypatch.setattr(ports['writer'],'create',fail_viewer)
    with ports['modeling_manual'].grant():
        answer=agent.call('modeling_workspace',dict(action='publish_confirm',identity=publication[2],
            expected_revision=1,request_id='fail',plan_id=plan['plan_id'],digest=plan['digest'],approved=True))
    assert not answer['ok']
    assert not (tmp_path/'project/model_previews').exists() and not (tmp_path/'project/models').exists()


def test_recovered_stale_plan_keeps_original_preview_setting(publication):
    agent,ports,identity=publication
    plan=preview_plan(publication)
    invoke(agent,ports,action='batch',identity=identity,expected_revision=1,
           request_id='changed',operations=[dict(op='rename',name='new')])
    row=next(p for p in invoke(agent,ports,action='publish_list',identity=identity)['items']
             if p['plan_id']==plan['plan_id'])
    assert row['confirmation_available'] is False and row['reprepare']['include_preview'] is True
