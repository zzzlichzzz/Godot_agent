"""Packaged core bytes and isolated installed-runtime smoke; not UI acceptance."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

import pytest
from tests.py.live.modeling_runtime import stop_owned_runtime

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
def test_packaged_core_sources_match_and_runtime_uses_own_project(tmp_path):
    raw = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not raw or not godot:
        pytest.skip('requires an explicitly selected installed executable and Godot')
    executable = Path(raw).resolve()
    assert executable.is_file() and Path(godot).is_file()
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(executable))
    sources=list((ROOT/'python/modules/modeling').rglob('*.py'))
    sources+=list((ROOT/'python/modules/publication').rglob('*.py'))
    sources += [ROOT/name for name in (
        'editor/core/modeling_scene_io.gd','python/substrate/engine/modeling_scene.py',
        'python/substrate/engine/godot_executable.py','python/substrate/fs/godot_io.py',
        'python/kernel/wal_log.py','python/modules/editing/write_apply/domain/core.py',
        'python/modules/editing/write_apply/ports.py','python/modules/editing/write_apply/module.py',
        'contract/capabilities/modeling_workspace.json',
        'python/substrate/fs/modeling_identity.py',
        'python/substrate/editor/modeling_manual.py','python/substrate/store/modeling_store.py',
        'python/substrate/store/workspace_lock.py','python/substrate/store/lock.py',
        'python/substrate/store/os_lease.py','python/runtime/bootstrap.py',
        'python/runtime/modeling_bindings.py','python/runtime/composition.py',
        'python/runtime/http_services.py','python/channels/http/routes_modeling.py',
        'python/channels/http/app.py','python/channels/http/exe_bootstrap.py',
        'python/channels/http/modeling_consent.py',
        'python/channels/http/read_consent.py','python/channels/http/routes_chat.py',
        'python/channels/http/session.py','python/substrate/editor/modeling_ai.py',
        'python/substrate/editor/modeling_mcp.py',
        'python/substrate/store/modeling_drafts.py',
        'python/substrate/assistant/modeling_recipient.py','python/substrate/llm/recipient.py',
        'python/substrate/assistant/interactive_gateway.py','python/substrate/assistant/chat_gateway.py',
        'python/modules/assistant/write/operations/modeling.py',
        'python/modules/assistant/write/operations/common_tool_defs.py',
        'python/modules/assistant/write/operations/tools_assistant_turn.py',
        'python/modules/assistant/write/operations/turn.py',
        'contract/capabilities/assistant_turn.json','contract/capabilities/modeling_ai.json',
        'contract/capabilities/modeling_skill.json')]
    for source in sources:
        if 'tests' in source.parts:
            continue
        key = source.relative_to(ROOT).as_posix()
        key = key if key in archive.toc else key.replace('/', '\\')
        assert archive.extract(key) == source.read_bytes(), key

    project, state = tmp_path/'project', tmp_path/'external-state'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    marker = project/'marker.txt'
    marker.write_bytes(b'MODELING-PACKAGED-SMOKE\n')
    before = hashlib.sha256(marker.read_bytes()).hexdigest()
    env = dict(os.environ, GODOT_AGENT_GODOT_BIN=godot,
               APPDATA=str(tmp_path/'roaming'), LOCALAPPDATA=str(tmp_path/'local'))
    endpoint = state/'http_endpoint.json'
    http = build_opener(ProxyHandler({}))
    with (tmp_path/'runtime.log').open('wb') as log:
        proc = subprocess.Popen([str(executable), '--project', str(project), '--state', str(state), '--port', '0'],
                                cwd=tmp_path, env=env, stdout=log, stderr=log)
        def call(path, data=None, token=None):
            token = token if token is not None else (state/'godot_agent_token.txt').read_text('utf-8').strip()
            port = json.loads(endpoint.read_text('utf-8'))['port']
            request = Request('http://127.0.0.1:'+str(port)+path,
                              None if data is None else json.dumps(data).encode(),
                              headers={'X-Agent-Token':token,'Content-Type':'application/json'})
            try:
                response=http.open(request, timeout=15)
            except HTTPError as error:
                response=error
            with response:
                return json.load(response)
        try:
            until = time.monotonic()+60
            while not endpoint.exists() and proc.poll() is None and time.monotonic()<until:
                time.sleep(.1)
            assert endpoint.exists(), 'isolated installed runtime did not publish its endpoint'
            assert call('/health')['ok']
            assert Path(call('/init', {})['project_root']).resolve() == project.resolve()
            tools = call('/tools/list')['tools']
            assert any(t['name']=='modeling_workspace' for t in tools)
            assert any(t['name']=='modeling_ai' for t in tools)
            assert call('/tools/call',dict(name='modeling_skill',args=dict(command='discover')))['ok']
            loaded=call('/tools/call',dict(name='modeling_skill',args=dict(command='load',sections=['rules'])))
            assert loaded['ok']
            from python.modules.modeling.skill.service import build_skill
            assert loaded['result']==build_skill(None).load(['rules'])
            assert 'Do not ask for repeated permission' in loaded['result']['text']
            mcp=call('/tools/call',dict(name='modeling_skill',args=dict(command='load',sections=['mcp'])))
            assert mcp['ok'] and mcp['result']==build_skill(None).load(['mcp'])
            assert call('/tools/call',dict(name='modeling_workspace',args=dict(action='list')))['kind']=='unavailable'
            result = call('/tools/call', {'name':'read','args':{'path':'res://marker.txt'}})
            assert result['ok'] and 'MODELING-PACKAGED-SMOKE' in str(result['result'])
            assert hashlib.sha256(marker.read_bytes()).hexdigest() == before
        finally:
            stop_owned_runtime(proc,state,http)
        assert proc.returncode == 0
        assert not endpoint.exists()
