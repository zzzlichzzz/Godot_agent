"""Actual registry + disk recovery adapter, not an alternative geometry executor."""
import pytest
from python.runtime.bootstrap import build_agent, default_ports
from python.substrate.store.modeling_store import ModelingStore


def assembled(tmp_path):
    project, state = tmp_path/'project', tmp_path/'state'
    project.mkdir(exist_ok=True)
    (project/'project.godot').write_text('config_version=5\n',encoding='utf-8')
    ports = default_ports(str(project),'test',state_dir=str(state))
    agent = build_agent(str(project),'test',ports=ports)
    return agent, ports


def invoke(agent, ports, **args):
    with ports['modeling_manual'].grant():
        answer = agent.call('modeling_workspace',args)
    assert answer['ok'], answer
    return answer['result']


def new(agent,ports,request='new'):
    return invoke(agent,ports,action='new',request_id=request,chat_id='manual',name='Chest')


def test_manual_batch_is_durable_atomic_and_idempotent(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = new(agent,ports)['identity']
    args = dict(action='batch',identity=identity,expected_revision=0,request_id='rename',
                operations=[dict(op='rename',name='Saved draft')])
    after = invoke(agent,ports,**args)
    assert after['dirty'] and after['can_undo']
    assert invoke(agent,ports,**args)['receipt']==after['receipt']
    restarted, fresh_ports = assembled(tmp_path)
    restored = invoke(restarted,fresh_ports,action='state',identity=identity)
    assert restored['summary']['name']=='Saved draft'
    assert restored['summary']['revision']==1
    undone = invoke(restarted,fresh_ports,action='undo',identity=identity,expected_revision=1,request_id='undo')
    assert undone['summary']['name']=='Chest'
    assert undone['summary']['revision']==2
    assert sorted(p.name for p in (tmp_path/'project').iterdir())==['project.godot']


def test_stale_client_and_failed_batch_leave_checkpoint_identical(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = new(agent,ports)['identity']
    store = ports['modeling_store']
    invoke(agent,ports,action='batch',identity=identity,expected_revision=0,request_id='edit',
           operations=[dict(op='rename',name='Changed')])
    before = store.load(identity['model_id'])
    for revision, operations, kind in [(0,[dict(op='rename',name='Stale')],'stale_plan'),
                                       (1,[dict(op='rename',name='Partial'),dict(op='arbitrary')],'invalid_input')]:
        with ports['modeling_manual'].grant():
            result = agent.call('modeling_workspace',dict(action='batch',identity=identity,
                expected_revision=revision,request_id='bad',operations=operations))
        assert result['kind']==kind
        assert store.load(identity['model_id'])==before


def test_reopen_invalidates_old_handle_and_keeps_ids_history(tmp_path):
    agent, ports = assembled(tmp_path)
    old = new(agent,ports)['identity']
    invoke(agent,ports,action='batch',identity=old,expected_revision=0,request_id='edit',
           operations=[dict(op='rename',name='Changed')])
    reopened = invoke(agent,ports,action='reopen',identity=old,expected_revision=1,request_id='reopen')
    assert reopened['identity']['model_id']==old['model_id']
    assert reopened['identity']['session_id']!=old['session_id']
    assert reopened['can_undo'] and reopened['dirty']
    with ports['modeling_manual'].grant():
        result = agent.call('modeling_workspace',dict(action='state',identity=old))
    assert result['kind']=='conflict'


def test_intent_exists_before_checkpoint_and_recovers_after_interruption(tmp_path,monkeypatch):
    agent, ports = assembled(tmp_path)
    identity = new(agent,ports)['identity']
    store = ports['modeling_store']
    before = store.load(identity['model_id'])
    original = store._atomic
    def fail_checkpoint(path,payload):
        if path.endswith('.json'):
            assert store._read(store._path(identity['model_id'],'.intent'))['before']==store.digest(before)
            raise OSError('injected crash after durable intent')
        original(path,payload)
    monkeypatch.setattr(store,'_atomic',fail_checkpoint)
    with ports['modeling_manual'].grant():
        result = agent.call('modeling_workspace',dict(action='batch',identity=identity,
            expected_revision=0,request_id='edit',operations=[dict(op='rename',name='Recovered')]))
    assert result['kind']=='internal'
    recovered = ModelingStore(tmp_path/'state', tmp_path/'project')
    recovered.root = store.root
    cp = recovered.load(identity['model_id'])
    assert cp['session']['document']['name']=='Recovered'
    assert cp['session']['document']['revision']==1


def test_corruption_is_explicit_and_never_overwritten(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = new(agent,ports)['identity']
    path = ports['modeling_store']._path(identity['model_id'])
    with open(path,'wb') as handle:
        handle.write(b'{broken')
    with ports['modeling_manual'].grant():
        result = agent.call('modeling_workspace',dict(action='state',identity=identity))
    assert result['kind']=='conflict'
    with open(path,'rb') as handle:
        assert handle.read()==b'{broken'


def test_dirty_close_needs_explicit_discard_and_scope_is_not_durable(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = new(agent,ports)['identity']
    invoke(agent,ports,action='batch',identity=identity,expected_revision=0,request_id='edit',
           operations=[dict(op='rename',name='Dirty')])
    args = dict(action='close',identity=identity,expected_revision=1,request_id='close',discard=False)
    with ports['modeling_manual'].grant():
        result = agent.call('modeling_workspace',args)
    assert result['kind']=='denied'
    assert agent.call('modeling_workspace',dict(action='list'))['kind']=='unavailable'
    assert invoke(agent,ports,**dict(args,discard=True))['receipt']['closed']


def test_os_process_death_releases_workspace_lock(tmp_path):
    import subprocess
    import sys
    from python.substrate.store.workspace_lock import WorkspaceLock
    code=('import os; from pathlib import Path; '
          'from python.substrate.store.modeling_store import ModelingStore; '
          f's=ModelingStore(Path({str(tmp_path)!r}),"crash"); '
          'scope=s.locked(); scope.__enter__(); os._exit(23)')
    result=subprocess.run([sys.executable,'-c',code],check=False,timeout=20)
    assert result.returncode==23
    store=ModelingStore(tmp_path,'crash')
    assert isinstance(store._file_lock,WorkspaceLock)
    with store.locked():
        assert store.ids()==[]


def test_addressed_read_uses_declared_view_and_world_placement(tmp_path):
    agent,ports=assembled(tmp_path)
    identity=new(agent,ports)['identity']
    invoke(agent,ports,action='batch',identity=identity,expected_revision=0,request_id='box',operations=[
        dict(op='add',type='box',id='box',name='Корпус')])
    result=invoke(agent,ports,action='read',identity=identity,query=dict(view='elements',fields=['id','name']))
    assert result['items']==[dict(id='box',name='Корпус')]
    placed=invoke(agent,ports,action='read',identity=identity,query=dict(view='placements',ids=['box']))
    assert placed['items'][0]['bounds']['size']==[1,1,1]
