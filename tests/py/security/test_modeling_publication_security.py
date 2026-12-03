"""No model JSON, stale view, foreign plan or path may authorize publication."""
import pytest
from tests.py.integration.test_modeling_publication import publication, prepare, decide
from tests.py.integration.test_modeling_workspace import invoke


def denied(agent, ports, **args):
    with ports['modeling_manual'].grant():
        answer = agent.call('modeling_workspace',args)
    assert not answer['ok'], answer
    return answer


@pytest.mark.parametrize('path',['../outside.gamodel.json','res://../outside.gamodel.json',
    'C:/outside.gamodel.json','res://addons/evil.gamodel.json','res://.agent_history/evil.gamodel.json'])
def test_unsafe_targets_never_reach_serializer(publication,tmp_path,monkeypatch,path):
    agent, ports, identity = publication
    calls = []
    monkeypatch.setattr(ports['modeling_scene'],'serialize',lambda spec:calls.append(spec))
    denied(agent,ports,action='publish_prepare',identity=identity,expected_revision=1,request_id='bad',path=path)
    assert calls==[]
    assert not (tmp_path/'project/models').exists()


def test_untrusted_direct_call_and_forged_consent_have_no_effect(publication,tmp_path):
    agent, ports, identity = publication
    plan = prepare(publication)
    args = dict(action='publish_confirm',identity=identity,expected_revision=1,request_id='decide',
                plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
    assert agent.call('modeling_workspace',args)['kind']=='unavailable'
    assert not agent.call('write_apply',dict(plan_id=plan['plan_id'],digest=plan['digest']))['ok']
    assert denied(agent,ports,**dict(args,confirmed=True))['kind']=='invalid_input'
    assert not (tmp_path/'project/models').exists()


def test_stale_geometry_after_undo_never_accepts_old_file_plan(publication,tmp_path):
    agent, ports, identity = publication
    plan = prepare(publication)
    invoke(agent,ports,action='batch',identity=identity,expected_revision=1,request_id='rename',operations=[dict(op='rename',name='Changed')])
    invoke(agent,ports,action='undo',identity=identity,expected_revision=2,request_id='undo')
    result = denied(agent,ports,action='publish_confirm',identity=identity,expected_revision=3,
        request_id='decision',plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
    assert result['kind']=='stale_plan'
    assert not (tmp_path/'project/models').exists()


def test_external_new_file_collision_before_apply_and_edit_before_rollback_are_preserved(publication,tmp_path):
    agent, ports, identity = publication
    plan = prepare(publication)
    target = tmp_path/'project/models/chest/chest.tscn'
    target.parent.mkdir(parents=True)
    target.write_bytes(b'external-before-apply')
    result = denied(agent,ports,action='publish_confirm',identity=identity,expected_revision=1,
        request_id='decision',plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
    assert result['kind'] in ('stale_plan','conflict')
    assert target.read_bytes()==b'external-before-apply'
    plan = prepare(publication,'new-preview')
    decide(publication,plan)
    target.write_bytes(b'external-before-rollback')
    result = denied(agent,ports,action='publish_rollback',identity=identity,expected_revision=1,
        request_id='rollback',plan_id=plan['plan_id'],digest=plan['digest'])
    assert result['kind']=='conflict'
    assert target.read_bytes()==b'external-before-rollback'


def test_missing_source_has_typed_not_found(publication):
    agent, ports, _ = publication
    result = denied(agent,ports,action='open',request_id='missing',chat_id='manual',
                    path='res://missing.gamodel.json')
    assert result['kind']=='not_found'


def test_oversize_existing_scene_is_rejected_before_wal(publication,tmp_path):
    from python.kernel.limits import READ_TEXT_MAX_BYTES
    agent, ports, identity = publication
    target = tmp_path/'project/models/chest/chest.tscn'
    target.parent.mkdir(parents=True)
    before = b'x'*(READ_TEXT_MAX_BYTES+1)
    target.write_bytes(before)
    plans_before = ports['journal'].plan_ids()
    result = denied(agent,ports,action='publish_prepare',identity=identity,expected_revision=1,
        request_id='oversize',path='res://models/chest/chest.gamodel.json')
    assert result['kind']=='invalid_input'
    assert ports['journal'].plan_ids()==plans_before
    assert target.read_bytes()==before


def test_confirmation_ttl_uses_immutable_creation_not_recent_journal_mtime(publication,tmp_path,monkeypatch):
    from python.modules.publication.files import service
    agent, ports, identity = publication
    plan = prepare(publication)
    created = ports['journal'].read(plan['plan_id'])[0]['detail']['created_epoch']
    monkeypatch.setattr(ports['journal'],'modified_at',lambda _id:created+901)
    monkeypatch.setattr(service.time,'time',lambda:created+901)
    result = denied(agent,ports,action='publish_confirm',identity=identity,expected_revision=1,
        request_id='expired',plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
    assert result['kind']=='not_found' and result['details']=={'state':'EXPIRED','ttl':900}
    assert not any(r['state']=='USER_CONFIRMED' for r in ports['journal'].read(plan['plan_id']))
    assert not (tmp_path/'project/models').exists()


def test_open_in_another_chat_does_not_inherit_publication_index(publication):
    agent, ports, identity = publication
    plan = prepare(publication)
    decide(publication,plan)
    invoke(agent,ports,action='close',identity=identity,expected_revision=1,request_id='close',discard=False)
    current = invoke(agent,ports,action='open',request_id='other-chat-open',chat_id='other',
        path='res://models/chest/chest.gamodel.json')['identity']
    assert invoke(agent,ports,action='publish_list',identity=current)['items']==[]
    result = denied(agent,ports,action='publish_rollback',identity=current,expected_revision=1,
        request_id='foreign',plan_id=plan['plan_id'],digest=plan['digest'])
    assert result['kind']=='conflict'
