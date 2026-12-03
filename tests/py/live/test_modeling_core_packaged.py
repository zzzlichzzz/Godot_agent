"""Packaged core bytes and isolated installed-runtime smoke; not UI acceptance."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.request import Request, build_opener, ProxyHandler

import pytest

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
    for source in (ROOT/'python/modules/modeling').rglob('*.py'):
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
            with http.open(request, timeout=15) as response:
                return json.load(response)
        try:
            until = time.monotonic()+60
            while not endpoint.exists() and proc.poll() is None and time.monotonic()<until:
                time.sleep(.1)
            assert endpoint.exists(), 'isolated installed runtime did not publish its endpoint'
            assert call('/health')['ok']
            assert Path(call('/init', {})['project_root']).resolve() == project.resolve()
            tools = call('/tools/list')['tools']
            assert not any(t['name'].startswith('modeling') for t in tools)
            result = call('/tools/call', {'name':'read','args':{'path':'res://marker.txt'}})
            assert result['ok'] and 'MODELING-PACKAGED-SMOKE' in str(result['result'])
            assert hashlib.sha256(marker.read_bytes()).hexdigest() == before
        finally:
            if endpoint.exists() and proc.poll() is None:
                call('/server/shutdown', {})
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
        assert proc.returncode == 0
        assert not endpoint.exists()
