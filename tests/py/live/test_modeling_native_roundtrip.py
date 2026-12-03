"""Real native controls -> installed HTTP -> core/store, on an owned ephemeral port."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.request import Request, build_opener, ProxyHandler

import pytest
from tests.py.live.modeling_runtime import stop_owned_runtime

ROOT=Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
@pytest.mark.parametrize('scenario,success_marker',[
    ('manual_roundtrip','MODELING_NATIVE_HTTP_ROUNDTRIP_OK'),
    ('publication_roundtrip','MODELING_NATIVE_PUBLICATION_OK')])
def test_native_numeric_gizmo_history_recovery_through_installed_server(tmp_path,scenario,success_marker):
    executable=os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    godot=os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not executable or not godot:
        pytest.skip('explicit real installed EXE and Godot required; not acceptance when skipped')
    assert Path(executable).is_file() and Path(godot).is_file()
    project,state=tmp_path/'project',tmp_path/'state'
    addon=project/'addons/godot_agent'
    addon.mkdir(parents=True)
    shutil.copytree(ROOT/'editor',addon/'editor',ignore=shutil.ignore_patterns('*.uid','__pycache__'))
    (project/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Modeling roundtrip"\n',encoding='utf-8')
    marker=project/'untouched.txt'
    marker.write_bytes(b'UNTOUCHED\r\n')
    shutil.copyfile(ROOT/f'tests/godot/modeling/{scenario}.gd',project/'probe.gd')
    env=dict(os.environ,APPDATA=str(tmp_path/'roaming'),LOCALAPPDATA=str(tmp_path/'local'))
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
            screenshot=tmp_path/'native-roundtrip.png'
            (project/'connection.json').write_text(json.dumps(dict(port=port,token=token,
                screenshot=str(screenshot),viewport_screenshot=str(tmp_path/'model-only.png'))),encoding='utf-8')
            try:
                probe=subprocess.run([godot,'--editor','--rendering-method','gl_compatibility','--path',str(project),'--script','probe.gd'],
                    capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,timeout=75)
            except subprocess.TimeoutExpired as error:
                output=(error.stdout or b'')+(error.stderr or b'')
                if isinstance(output,bytes):
                    output=output.decode('utf-8',errors='replace')
                (tmp_path/'godot.log').write_text(output,encoding='utf-8')
                raise
            output=probe.stdout+probe.stderr
            (tmp_path/'godot.log').write_text(output,encoding='utf-8')
            assert probe.returncode==0 and success_marker in output,output
            assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output,output
            assert screenshot.is_file() and screenshot.stat().st_size>1000
            assert marker.read_bytes()==b'UNTOUCHED\r\n'
            if scenario=='publication_roundtrip':
                assert not (project/'models').exists(),'confirmed rollback must remove only its own new paths'
        finally:
            stop_owned_runtime(proc,state,http)
        assert proc.returncode==0
        assert not endpoint.exists()
