"""Dispatcher/funnel regressions with a serializer double, not native export proof."""
from base64 import b64decode
from pathlib import Path
import pytest
from tests.py.integration.test_modeling_workspace import assembled, invoke, new

SCENE = b'[gd_scene format=3]\n\n[node name="SerializerDouble" type="Node3D"]\n'


@pytest.fixture
def publication(tmp_path,monkeypatch):
    agent, ports = assembled(tmp_path)
    monkeypatch.setattr(ports['modeling_scene'],'serialize',lambda _spec:SCENE)
    identity = new(agent,ports)['identity']
    invoke(agent,ports,action='batch',identity=identity,expected_revision=0,request_id='add',
           operations=[dict(op='add',id='body',type='box')])
    return agent, ports, identity


def prepare(publication,request='prepare',revision=1):
    agent, ports, identity = publication
    return invoke(agent,ports,action='publish_prepare',identity=identity,expected_revision=revision,
                  request_id=request,path='res://models/chest/chest.gamodel.json')


def decide(publication,plan,approved=True,revision=1):
    agent, ports, identity = publication
    return invoke(agent,ports,action='publish_confirm',identity=identity,expected_revision=revision,
                  request_id='decision',plan_id=plan['plan_id'],digest=plan['digest'],approved=approved)


def test_prepare_full_preview_refusal_and_idempotent_apply_rollback(publication,tmp_path):
    agent, ports, identity = publication
    plan = prepare(publication)
    assert plan==prepare(publication)
    assert not (tmp_path/'project/models').exists()
    assert plan['directories']==['res://models','res://models/chest']
    before = ports['modeling_store'].load(identity['model_id'])['session']
    for file in plan['files']:
        page = invoke(agent,ports,action='publish_preview',identity=identity,
            plan_id=plan['plan_id'],digest=plan['digest'],path=file['path'],side='after',offset=0,limit=32768)
        expected = SCENE if file['path'].endswith('.tscn') else ports['modeling_core'].serialize(before['document'])
        assert b64decode(page['bytes_b64'])==expected and page['next_offset'] is None
    assert decide(publication,plan,False)['receipt']['state']=='REJECTED'
    assert not (tmp_path/'project/models').exists()
    plan = prepare(publication,'approved-prepare')
    receipt = decide(publication,plan)
    assert not receipt['dirty'] and receipt['receipt']['state']=='COMMITTED'
    source = tmp_path/'project/models/chest/chest.gamodel.json'
    assert ports['modeling_core'].parse(source.read_bytes())==before['document']
    assert source.with_name('chest.tscn').read_bytes()==SCENE
    journal = ports['journal'].read(plan['plan_id'])
    assert journal[0]['state']=='PREPARED'
    assert len([r for r in journal if r['state']=='EFFECT_INTENT'])==4
    assert decide(publication,plan)['receipt']==receipt['receipt']
    assert ports['journal'].read(plan['plan_id'])==journal
    rolled = invoke(agent,ports,action='publish_rollback',identity=identity,expected_revision=1,
        request_id='rollback',plan_id=plan['plan_id'],digest=plan['digest'])
    assert rolled['dirty'] and rolled['receipt']['state']=='ROLLED_BACK'
    assert not (tmp_path/'project/models').exists()
    assert ports['modeling_store'].load(identity['model_id'])['session']==before


def test_second_file_failure_rolls_back_only_transaction_owned_paths(publication,tmp_path,monkeypatch):
    agent, ports, _ = publication
    original_project = (tmp_path/'project/project.godot').read_bytes()
    plan = prepare(publication)
    original = ports['writer'].create
    observed = []
    def fail_second(rel,raw):
        entries = ports['journal'].read(plan['plan_id'])
        assert any(r.get('state')=='EFFECT_INTENT' and r.get('target')=='res://'+rel for r in entries)
        observed.append(rel)
        if rel.endswith('.tscn'):
            raise OSError('injected second-file failure')
        return original(rel,raw)
    monkeypatch.setattr(ports['writer'],'create',fail_second)
    with ports['modeling_manual'].grant():
        failed = agent.call('modeling_workspace',dict(action='publish_confirm',identity=publication[2],
            expected_revision=1,request_id='decision',plan_id=plan['plan_id'],digest=plan['digest'],approved=True))
    assert not failed['ok'] and len(observed)==2
    assert not (tmp_path/'project/models').exists()
    assert (tmp_path/'project/project.godot').read_bytes()==original_project


def test_saved_source_opens_with_new_session_and_preserves_ids(publication,tmp_path):
    agent, ports, identity = publication
    plan = prepare(publication)
    decide(publication,plan)
    invoke(agent,ports,action='close',identity=identity,expected_revision=1,request_id='close',discard=False)
    opened = invoke(agent,ports,action='open',request_id='open',chat_id='manual',
                    path='res://models/chest/chest.gamodel.json')
    assert opened['identity']['model_id']==identity['model_id']
    assert opened['identity']['session_id']!=identity['session_id']
    assert not opened['dirty'] and opened['summary']['revision']==1
    rows = invoke(agent,ports,action='read',identity=opened['identity'],query=dict(view='elements',fields=['id']))
    assert [r['id'] for r in rows['items']]==['body']


def test_prepare_retry_uses_immutable_plan_without_rerunning_serializer(publication,monkeypatch):
    first = prepare(publication)
    def unavailable(_spec):
        raise AssertionError('an idempotent retry must not serialize again')
    monkeypatch.setattr(publication[1]['modeling_scene'],'serialize',unavailable)
    assert prepare(publication)==first


def test_same_chat_open_retains_file_receipts_but_not_old_confirmation_authority(publication,tmp_path):
    agent, ports, identity = publication
    plan = prepare(publication)
    decide(publication,plan)
    invoke(agent,ports,action='close',identity=identity,expected_revision=1,request_id='close',discard=False)
    current = invoke(agent,ports,action='open',request_id='reopen-file',chat_id='manual',
                     path='res://models/chest/chest.gamodel.json')['identity']
    records = invoke(agent,ports,action='publish_list',identity=current)['items']
    assert len(records)==1 and records[0]['state']=='COMMITTED'
    with ports['modeling_manual'].grant():
        stale = agent.call('modeling_workspace',dict(action='publish_confirm',identity=current,
            expected_revision=1,request_id='old-confirmation',plan_id=plan['plan_id'],digest=plan['digest'],approved=True))
    assert stale['kind']=='stale_plan'
    result = invoke(agent,ports,action='publish_rollback',identity=current,expected_revision=1,
        request_id='explicit-file-rollback',plan_id=plan['plan_id'],digest=plan['digest'])
    assert result['receipt']['state']=='ROLLED_BACK'
    assert not (tmp_path/'project/models').exists()
