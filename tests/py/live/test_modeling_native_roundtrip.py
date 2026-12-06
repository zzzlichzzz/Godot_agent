"""Real native controls -> installed HTTP -> core/store, on an owned ephemeral port."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, build_opener, ProxyHandler

import pytest
from tests.py.live.modeling_runtime import stop_owned_runtime
from tests.py.live.editor_probe import enable_probe

ROOT=Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
@pytest.mark.parametrize('scenario,success_marker',[
    ('manual_roundtrip','MODELING_NATIVE_HTTP_ROUNDTRIP_OK'),
    ('publication_roundtrip','MODELING_NATIVE_PUBLICATION_OK')])
def test_native_numeric_gizmo_history_recovery_through_installed_server(tmp_path,scenario,success_marker):
    run_native_roundtrip(tmp_path,scenario,success_marker,editor_plugin=True)
    output=(tmp_path/'godot.log').read_text('utf-8')
    assert 'ERROR:' not in output,output


def run_native_roundtrip(tmp_path,scenario,success_marker,*,provider_config=None,scenario_directory='modeling',editor_plugin=False,interaction=None):
    executable=os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    godot=os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not executable or not godot:
        pytest.skip('explicit real installed EXE and Godot required; not acceptance when skipped')
    assert Path(executable).is_file() and Path(godot).is_file()
    project,state=tmp_path/'project',tmp_path/'state'
    addon=project/'addons/godot_agent'
    addon.mkdir(parents=True,exist_ok=True)  # A fixture may preseed assets, but not the copied editor.
    shutil.copytree(ROOT/'editor',addon/'editor',ignore=shutil.ignore_patterns('*.uid','__pycache__'))
    (project/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Modeling roundtrip"\n',encoding='utf-8')
    marker=project/'untouched.txt'
    marker.write_bytes(b'UNTOUCHED\r\n')
    shutil.copyfile(ROOT/f'tests/godot/{scenario_directory}/{scenario}.gd',project/'probe.gd')
    env=dict(os.environ,APPDATA=str(tmp_path/'roaming'),LOCALAPPDATA=str(tmp_path/'local'))
    if provider_config:
        private=state/'api_config'
        private.mkdir(parents=True)
        (private/'api_keys.json').write_text(json.dumps(provider_config),encoding='utf-8')
        env['GODOT_AGENT_CONFIG_DIR']=str(private)
    imported=subprocess.run([godot,'--headless','--editor','--path',str(project),'--import'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,timeout=120)
    assert imported.returncode==0,imported.stdout+imported.stderr
    endpoint=state/'http_endpoint.json'
    http=build_opener(ProxyHandler({}))
    with (tmp_path/'runtime.log').open('wb') as log:
        proc=subprocess.Popen([executable,'--project',str(project),'--state',str(state),'--port','0'],
            cwd=tmp_path,env=env,stdout=log,stderr=log)
        try:
            until=time.monotonic()+60
            while not endpoint.exists() and proc.poll() is None and time.monotonic()<until:
                time.sleep(.1)
            assert endpoint.exists(),'owned installed server did not start'
            port=json.loads(endpoint.read_text('utf-8'))['port']
            token=(state/'godot_agent_token.txt').read_text('utf-8').strip()
            chat_id=''
            if provider_config:
                data=json.dumps(dict(kind='api',**provider_config['defaults'])).encode('utf-8')
                req=Request(f'http://127.0.0.1:{port}/chats/new',data=data,
                    headers={'X-Agent-Token':token,'Content-Type':'application/json'},method='POST')
                with http.open(req,timeout=20) as response:
                    created=json.load(response)
                assert created.get('ok'), 'configured provider chat unavailable; no provider request made'
                chat_id=created['current_id']
                probe_request=Request(f'http://127.0.0.1:{port}/api/test',
                    data=json.dumps(provider_config['defaults']).encode('utf-8'),
                    headers={'X-Agent-Token':token,'Content-Type':'application/json'},method='POST')
                with http.open(probe_request,timeout=60) as response:
                    readiness=json.load(response)
                (tmp_path/'provider-readiness.json').write_text(json.dumps(readiness),encoding='utf-8')
                assert readiness.get('ok'),str(readiness.get('error','provider probe failed'))[:700]
            screenshot=tmp_path/'native-roundtrip.png'
            (project/'connection.json').write_text(json.dumps(dict(port=port,token=token,
                chat_id=chat_id,evidence=str(tmp_path/'provider-evidence.json'),
                screenshot=str(screenshot),viewport_screenshot=str(tmp_path/'model-only.png'))),encoding='utf-8')
            if editor_plugin: enable_probe(project)
            try:
                command=[godot,'--editor','--rendering-method','gl_compatibility','--path',str(project)]
                with (tmp_path/'godot.log').open('w',encoding='utf-8') as native_log, subprocess.Popen(
                        command+([] if editor_plugin else ['--script','probe.gd']),
                        stdout=native_log,stderr=native_log,env=env) as child:
                    try:
                        with ThreadPoolExecutor(max_workers=1) as pool:
                            work=pool.submit(interaction,project,state) if interaction else None
                            if work:
                                def stop_failed_interaction(task):
                                    if task.exception() is not None and child.poll() is None: child.terminate()
                                work.add_done_callback(stop_failed_interaction)
                            child.wait(timeout=180 if provider_config else 75)
                            if work: work.result(timeout=5)
                        native_log.flush()
                        probe=subprocess.CompletedProcess(command,child.returncode,
                            (tmp_path/'godot.log').read_text('utf-8',errors='replace'),'')
                    except BaseException:
                        if child.poll() is None: child.kill()
                        child.wait(timeout=15)
                        native_log.flush()
                        raise
            except subprocess.TimeoutExpired as error:
                raise
            output=probe.stdout+probe.stderr
            (tmp_path/'godot.log').write_text(output,encoding='utf-8')
            assert probe.returncode==0 and success_marker in output,output
            assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output,output
            if editor_plugin: assert 'Parameter "current_window" is null' not in output,output
            assert screenshot.is_file() and screenshot.stat().st_size>1000
            assert marker.read_bytes()==b'UNTOUCHED\r\n'
            if scenario=='publication_roundtrip':
                assert not (project/'models').exists(),'confirmed rollback must remove only its own new paths'
        finally:
            stop_owned_runtime(proc,state,http)
        assert proc.returncode==0
        assert not endpoint.exists()
