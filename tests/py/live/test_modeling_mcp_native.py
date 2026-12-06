"""Opt-in actual OpenCode MCP -> native context consent/auto-apply/publication.

Run with an owned fresh GODOT_AGENT_MODELING_MCP_LIVE_ROOT. Configure the real
MCP client for ROOT/project and ROOT/state/rebuild_state. Native phase/evidence
files are private test rendezvous, never project/tool-result commands. An external
agent must perform the real MCP calls; no packet/provider double fills them in.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.request import build_opener,ProxyHandler

import pytest
from tests.py.live.modeling_runtime import stop_owned_runtime
from tests.py.live.editor_probe import enable_probe

ROOT=Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
def test_actual_external_mcp_native_modeling(tmp_path):
    selected=os.environ.get('GODOT_AGENT_MODELING_MCP_LIVE_ROOT')
    executable=os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    godot=os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not selected or not executable or not godot:
        pytest.skip('explicit owned external MCP rendezvous, installed EXE and Godot required')
    root=Path(selected).resolve()
    assert not root.exists(),'MCP rendezvous must be a fresh owned test directory'
    assert Path(executable).is_file() and Path(godot).is_file()
    root.mkdir(parents=True)
    project,state=root/'project',root/'state'
    addon=project/'addons/godot_agent'
    addon.mkdir(parents=True)
    shutil.copytree(ROOT/'editor',addon/'editor',ignore=shutil.ignore_patterns('*.uid','__pycache__'))
    shutil.copyfile(ROOT/'tests/godot/modeling/mcp_roundtrip.gd',project/'probe.gd')
    (project/'project.godot').write_text('config_version=5\n[application]\nconfig/name="MCP modeling acceptance"\n',encoding='utf-8')
    marker=project/'untouched.txt'
    marker.write_bytes(b'UNTOUCHED\r\n')
    control=root/'control'
    control.mkdir()
    env=dict(os.environ,APPDATA=str(root/'roaming'),LOCALAPPDATA=str(root/'local'))
    imported=subprocess.run([godot,'--headless','--editor','--path',str(project),'--import'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,timeout=120)
    assert imported.returncode==0,imported.stdout+imported.stderr
    enable_probe(project)
    http=build_opener(ProxyHandler({}))
    endpoint=state/'http_endpoint.json'
    connection=project/'connection.json'
    with (root/'runtime.log').open('wb') as log:
        proc=subprocess.Popen([executable,'--project',str(project),'--state',str(state),'--port','0'],
            cwd=root,env=env,stdout=log,stderr=log)
        try:
            deadline=time.monotonic()+60
            while not endpoint.exists() and proc.poll() is None and time.monotonic()<deadline:
                time.sleep(.1)
            assert endpoint.exists(),'owned MCP acceptance HTTP runtime did not start'
            port=json.loads(endpoint.read_text('utf-8'))['port']
            token=(state/'godot_agent_token.txt').read_text('utf-8').strip()
            connection.write_text(json.dumps(dict(port=port,token=token,control=str(control),
                evidence=str(root/'native-evidence.json'),model_image=str(root/'model-only.png'),
                preview_image=str(root/'native-proposal.png'))),encoding='utf-8')
            (root/'ready.json').write_text(json.dumps(dict(project=str(project),
                mcp_state=str(state/'rebuild_state'),control=str(control))),encoding='utf-8')
            native=subprocess.Popen([godot,'--editor','--rendering-method','gl_compatibility',
                '--path',str(project)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env)
            try:
                output,_=native.communicate(timeout=660)
            except subprocess.TimeoutExpired:
                native.kill()
                output,_=native.communicate(timeout=15)
                (root/'godot.log').write_bytes(output)
                raise
            (root/'godot.log').write_bytes(output)
            text=output.decode('utf-8',errors='replace')
            assert native.returncode==0 and 'MODELING_REAL_EXTERNAL_MCP_OK' in text,text
            assert 'SCRIPT ERROR' not in text and 'Parse Error' not in text,text
            assert 'ERROR:' not in text,text
            evidence=json.loads((root/'native-evidence.json').read_text('utf-8'))
            assert evidence['stage']=='DONE' and evidence['details']['scene_loaded']
            assert evidence['details']['one_step_undo'] and evidence['details']['manual_lid_preserved']
            assert evidence['details']['automatic_apply']
            assert evidence['details']['no_context_dialogs']
            assert evidence['details']['automatic_renewal']
            assert evidence['details']['four_symmetric_feet']
            assert evidence['details']['images_sent'] is False
            assert marker.read_bytes()==b'UNTOUCHED\r\n'
            for name in ('chest.gamodel.json','chest.tscn'):
                assert (project/'models/mcp_chest'/name).stat().st_size>0
            assert (root/'model-only.png').stat().st_size>1000
        finally:
            stop_owned_runtime(proc,state,http)
            connection.unlink(missing_ok=True)
        assert proc.returncode==0 and not endpoint.exists()
