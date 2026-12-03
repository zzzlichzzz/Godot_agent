"""Real installed writer, second-file failure, abrupt owned-job death and restart."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request,build_opener,ProxyHandler
import pytest
from python.modules.modeling.editor.app import ModelingCore
from tests.py.live.modeling_runtime import stop_owned_runtime


@contextmanager
def server(exe,project,state,log_path,with_job=False):
    http=build_opener(ProxyHandler({}))
    job=None
    endpoint=state/'http_endpoint.json'
    previous=json.loads(endpoint.read_text('utf-8')).get('session_id') if endpoint.exists() else None
    with log_path.open('wb') as log:
        proc=subprocess.Popen([str(exe),'--project',str(project),'--state',str(state),'--port','0'],
            stdout=log,stderr=subprocess.STDOUT)
        try:
            if with_job:
                from tests.py.live.modeling_windows import OwnedJob
                job=OwnedJob(proc)
            address=None
            deadline=time.monotonic()+60
            while proc.poll() is None and time.monotonic()<deadline:
                if endpoint.exists():
                    candidate=json.loads(endpoint.read_text('utf-8'))
                    if candidate.get('session_id') and candidate['session_id']!=previous:
                        address=candidate
                        break
                time.sleep(.1)
            assert address is not None,'owned runtime did not publish a fresh endpoint'
            assert address['host']=='127.0.0.1'
            if job:
                assert job.contains(address['pid']),'onefile worker escaped the owned job'
            token=(state/'godot_agent_token.txt').read_text('utf-8').strip()
            headers={'X-Agent-Token':token,'Content-Type':'application/json',
                'X-Modeling-Project':hashlib.sha256(project.resolve().as_posix().rstrip('/').encode()).hexdigest()}
            def call(action,**args):
                request=Request('http://127.0.0.1:'+str(address['port'])+'/modeling/manual',
                    json.dumps(dict(action=action,**args)).encode(),headers=headers)
                try:
                    response=http.open(request,timeout=35)
                except HTTPError as error:
                    response=error
                with response:
                    return json.load(response)
            yield call,job
        finally:
            stop_owned_runtime(proc,state,http)
            if job:
                job.close()


@pytest.mark.needs_live
@pytest.mark.skipif(os.name!='nt',reason='Windows native sharing and owned process-job boundary')
def test_installed_partial_publication_crash_and_exact_restart_recovery(tmp_path):
    from tests.py.live.modeling_windows import prevent_replace
    exe=Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE',''))
    godot=Path(os.environ.get('GODOT_AGENT_GODOT_BIN',''))
    if not exe.is_file() or not godot.is_file():
        pytest.skip('explicit installed runtime and real Godot required')
    project=tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n',encoding='utf-8')
    marker=project/'untouched.bin'
    marker.write_bytes(b'NEVER-ROLL-BACK-ME\x00\xff')
    state=tmp_path/'state'
    source=project/'model.gamodel.json'
    scene=project/'model.tscn'
    with server(exe,project,state,tmp_path/'before-crash.log',True) as (call,job):
        created=call('new',chat_id='manual',name='Crash fixture',request_id='new')
        assert created.get('ok'),created
        handle=created['result']
        source_before=ModelingCore.serialize(ModelingCore.new(handle['identity']['model_id']))
        scene_before=b'; old exported bytes\r\n[gd_scene format=4]\r\n[node name="Before" type="Node3D"]\r\n'
        source.write_bytes(source_before)
        scene.write_bytes(scene_before)
        edited=call('batch',identity=handle['identity'],expected_revision=0,request_id='box',
            operations=[dict(op='add',id='body',type='box')])
        assert edited.get('ok'),edited
        handle=edited['result']
        prepared=call('publish_prepare',identity=handle['identity'],expected_revision=1,
            request_id='save',path='res://model.gamodel.json')
        assert prepared.get('ok'),prepared
        plan=prepared['result']
        journals=list(state.rglob(plan['plan_id']+'.jsonl'))
        assert len(journals)==1
        journal=journals[0]
        def events():
            return [json.loads(line) for line in journal.read_text('utf-8').splitlines() if line]
        assert [row['state'] for row in events()]==['PREPARED']
        assert source.read_bytes()==source_before and scene.read_bytes()==scene_before
        with prevent_replace(scene),ThreadPoolExecutor(max_workers=1) as pool:
            pending=pool.submit(call,'publish_confirm',identity=handle['identity'],expected_revision=1,
                request_id='confirm',plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
            deadline=time.monotonic()+30
            while source.read_bytes()==source_before and not pending.done() and time.monotonic()<deadline:
                time.sleep(.001)
            assert source.read_bytes()!=source_before,'first real Godot write was not observed'
            with prevent_replace(source):
                assert source.read_bytes()!=source_before,'rollback won before fault barrier'
                assert scene.read_bytes()==scene_before,'blocked second file changed'
                records=events()
                assert any(row['state']=='EFFECT_INTENT' and row.get('target')=='res://model.gamodel.json' for row in records)
                assert not any(row['state']=='COMMITTED' for row in records)
                job.crash()
                assert source.read_bytes()!=source_before
            try:
                result=pending.result(timeout=10)
            except OSError:
                result=None  # An abrupt worker death is expected, never a successful receipt.
            assert result is None or not result.get('ok'),result
    assert scene.read_bytes()==scene_before and marker.read_bytes()==b'NEVER-ROLL-BACK-ME\x00\xff'
    with server(exe,project,state,tmp_path/'after-restart.log') as (call,_):
        recovered=call('state',identity=handle['identity'])
        assert recovered.get('ok'),recovered
        assert source.read_bytes()==source_before and scene.read_bytes()==scene_before
        assert marker.read_bytes()==b'NEVER-ROLL-BACK-ME\x00\xff'
        records=events()
        assert any(row['state']=='ROLLED_BACK' for row in records)
        assert not any(row['state']=='COMMITTED' for row in records)
