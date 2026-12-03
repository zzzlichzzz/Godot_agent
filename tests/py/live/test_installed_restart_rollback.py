"""Confirmed WAL survives two genuine onefile processes on an owned ephemeral port."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import pytest

ROOT = Path(__file__).resolve().parents[3]


def physical(project):
    return {p.relative_to(project).as_posix(): p.read_bytes()
            for p in project.rglob('*') if p.is_file()}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


@pytest.mark.needs_live
@pytest.mark.parametrize('foreign_edit', [False, True], ids=['rollback', 'later-edit-conflict'])
def test_installed_confirmation_and_rollback_after_restart(tmp_path, foreign_edit):
    supplied = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not supplied or not godot:
        pytest.skip('requires the installed native executable and real Godot')
    project = tmp_path/'temporary project с пробелом'
    addon = project/'addons/renamed Godot Agent'
    binary = addon/'python/dist'/('godot_agent_server.exe' if os.name == 'nt' else 'godot_agent_server')
    binary.parent.mkdir(parents=True)
    shutil.copy2(supplied, binary)
    sha = hashlib.sha256(Path(supplied).read_bytes()).digest()
    assert hashlib.sha256(binary.read_bytes()).digest() == sha
    shutil.copyfile(ROOT/'plugin.cfg', addon/'plugin.cfg')
    (project/'project.godot').write_bytes(b'config_version=5\n[application]\nconfig/name="RestartRollback"\n')
    (project/'marker.bin').write_bytes(b'user fixture bytes\r\n\x00\xff')
    state = tmp_path/'external-profile'
    state.mkdir()
    endpoint = state/'http_endpoint.json'
    env = dict(os.environ, APPDATA=str(tmp_path/'roaming'), LOCALAPPDATA=str(tmp_path/'local'),
               XDG_DATA_HOME=str(tmp_path/'data'), XDG_STATE_HOME=str(tmp_path/'state'),
               GODOT_AGENT_CONFIG_DIR=str(tmp_path/'external-config'))
    http = build_opener(ProxyHandler({}), NoRedirect())
    initial = physical(project)
    first_token = None
    content = b'extends Node\nconst RESTART_PROBE = 101\n'

    @contextmanager
    def running(label):
        nonlocal first_token
        assert not endpoint.exists()
        owner = None
        token = None
        base = None

        def request(path, payload=None):
            req = Request(base+path, None if payload is None else json.dumps(payload).encode('utf-8'),
                          headers={'X-Agent-Token': token, 'Content-Type': 'application/json'})
            try:
                with http.open(req, timeout=30) as response:
                    return response.status, json.loads(response.read(4_000_001))
            except HTTPError as error:
                return error.code, json.loads(error.read(4_000_001))

        def call(name, args, *, denied=None):
            status, answer = request('/tools/call', {'name': name, 'args': args})
            if denied:
                assert status >= 400 and not answer['ok'] and answer['kind'] == denied, answer
                return answer
            assert status == 200 and answer['ok'], answer
            return answer['result']

        with (tmp_path/(label+'.log')).open('xb') as log:
            proc = subprocess.Popen([str(binary), '--project', str(project), '--state', str(state), '--port', '0'],
                                    cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            try:
                deadline = time.monotonic()+80
                while not endpoint.exists() and proc.poll() is None and time.monotonic() < deadline:
                    time.sleep(.1)
                assert endpoint.is_file(), 'Owned executable did not publish its endpoint: '+str(tmp_path/(label+'.log'))
                owner = json.loads(endpoint.read_text('utf-8'))
                assert owner['host'] == '127.0.0.1' and 1024 <= owner['port'] <= 65535
                assert owner['port'] != 5000
                base = 'http://127.0.0.1:'+str(owner['port'])
                token = (state/'godot_agent_token.txt').read_text('utf-8').strip()
                assert token
                if first_token is None:
                    first_token = token
                else:
                    assert token == first_token
                status, health = request('/health')
                assert status == 200 and health['ok'] and health['write_confirmation_required']
                yield call
            finally:
                try:
                    if owner is not None and endpoint.exists() and json.loads(endpoint.read_text('utf-8')) == owner:
                        status, answer = request('/server/shutdown', {})
                        assert status == 200 and answer['ok']
                    assert proc.wait(timeout=30) == 0
                    assert not endpoint.exists()
                finally:
                    if proc.poll() is None:
                        if os.name == 'nt':
                            subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False)
                        else:
                            proc.kill()
                        proc.wait(timeout=15)

    with running('first') as call:
        plan = call('assistant_plan', {'action': {'action': 'create_file',
                    'path': 'res://created.gd', 'content': content.decode('utf-8')}})
        assert plan['state'] == 'PREPARED' and physical(project) == initial
        journal = next(state.rglob(plan['plan_id']+'.jsonl'))
        assert journal.stat().st_size > 0  # Genuine WAL already exists before any project effect.
        call('write_apply', dict(plan_id=plan['plan_id'], digest=plan['digest']), denied='denied')
        assert physical(project) == initial
        receipt = call('assistant_confirm', dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
        assert receipt['state'] == 'COMMITTED'
        assert physical(project) == dict(initial, **{'created.gd': content})

    with running('second') as call:
        assert physical(project) == dict(initial, **{'created.gd': content})
        args = dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
        if foreign_edit:
            (project/'created.gd').write_bytes(b'extends Node\n# independent later fixture edit\n')
            changed = physical(project)
            call('assistant_rollback', args, denied='conflict')
            assert physical(project) == changed
        else:
            rolled = call('assistant_rollback', args)
            assert rolled['state'] == 'ROLLED_BACK' and physical(project) == initial
        prepared = json.loads(journal.read_text('utf-8').splitlines()[0])
        assert prepared['detail']['policy']['agent_dir'] == str(addon.resolve()).replace('\\', '/').casefold()
    assert hashlib.sha256(binary.read_bytes()).digest() == sha
    assert hashlib.sha256(Path(supplied).read_bytes()).digest() == sha
