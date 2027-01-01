"""Exercise the shipped zero-argument launcher, including a subsequent Explorer launch."""
import json
import hashlib
import base64
import gzip
import os
from pathlib import Path
import shutil
import socket
import statistics
import subprocess
import time
from urllib.request import Request, build_opener, ProxyHandler

import pytest

from python.substrate.deployment.installation import lease
from python.channels.http.listener import _pid_alive

ROOT = Path(__file__).resolve().parents[3]
PROBE = '''extends SceneTree
func _initialize(): call_deferred("run")
func run():
    var link = load("res://addons/Godot_agent-development с пробелом/editor/native/agent_navigation_link.gd").new()
    get_root().add_child(link)
    var card = load("res://addons/Godot_agent-development с пробелом/editor/native/AgentMessageCard.tscn").instantiate()
    if not card.get_script().resource_path.begins_with("res://addons/Godot_agent-development с пробелом/"): quit(4); return
    card.free()
    AgentServer.json_headers(true)
    var ok = link._launch_server_process()
    if not ok: quit(3); return
    var deadline := Time.get_ticks_msec() + 45000
    while link._server_launch_result.is_empty() and Time.get_ticks_msec() < deadline:
        await process_frame
    var result: Dictionary = link._server_launch_result
    quit(0 if int(result.get("pid", 0)) > 0 else 5)
'''


def _process_exited(pid):
    # Observe only; a PID is never permission to unlock or terminate a process.
    if os.name == 'nt':
        return not _pid_alive(pid)
    try:
        status = Path(f'/proc/{pid}/status').read_text('utf-8')
    except FileNotFoundError:
        return True
    state, = [line.split()[1] for line in status.splitlines() if line.startswith('State:')]
    return state in ('Z', 'X')  # An exited orphan may await its parent's reap.


def _wait_for_shutdown(addon, endpoint, pid, timeout=15):
    started = time.monotonic()
    while True:
        exited = _process_exited(pid)
        remaining = endpoint.exists()
        busy = True
        try:
            with lease(addon, exclusive=True):
                busy = False
        except BlockingIOError:
            pass
        evidence = dict(pid=pid, process_exited=exited, endpoint_present=remaining,
                        lease_busy=busy, seconds=round(time.monotonic() - started, 3))
        if exited and not remaining and not busy:
            return evidence
        assert time.monotonic() - started < timeout, f'Installed server shutdown incomplete: {evidence}'
        time.sleep(.05)


@pytest.mark.needs_live
@pytest.mark.parametrize('custom', [False] if os.name=='nt' else [False, True])
def test_packaged_exe_from_godot_then_standalone(tmp_path, custom):
    binary = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not binary or not godot:
        pytest.skip('requires a native packaged executable and a Godot editor')
    with socket.socket() as sock:
        if os.name == 'posix': sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try: sock.bind(('127.0.0.1', 5000)); sock.listen(1)
        except OSError: pytest.skip('native panel port in use')
    project = tmp_path / 'тест запуска'; addon = project / 'addons/Godot_agent-development с пробелом'
    shutil.copytree(ROOT / 'editor/native', addon / 'editor/native')
    exe = addon / 'python/dist' / ('godot_agent_server.exe' if os.name=='nt' else 'godot_agent_server')
    exe.parent.mkdir(parents=True); shutil.copy2(binary, exe)
    assert hashlib.sha256(exe.read_bytes()).digest() == hashlib.sha256(Path(binary).read_bytes()).digest()
    shutil.copyfile(ROOT / 'plugin.cfg', addon / 'plugin.cfg')
    config = 'config_version=5\n[application]\nconfig/name="Проверка запуска"\n'
    if custom: config += 'config/use_custom_user_dir=true\nconfig/custom_user_dir_name="Студия/Game: One"\n'
    (project / 'project.godot').write_text(config, 'utf-8')
    (project / 'launch.gd').write_text(PROBE, 'utf-8')
    (project / 'marker.txt').write_text('startup fixture', 'utf-8')
    env = dict(os.environ, APPDATA=str(tmp_path / 'roaming'), LOCALAPPDATA=str(tmp_path / 'local'))
    if os.name=='nt':
        env['PATH']=str(Path(os.environ['SystemRoot'])/'System32')
        state = Path(env['APPDATA']) / 'Godot/app_userdata/Проверка запуска'
    else:
        home = tmp_path/'home'; data = tmp_path/'XDG с пробелами' if custom else home/'.local/share'
        env.update(HOME=str(home), XDG_STATE_HOME=str(tmp_path/'state'), PATH='/usr/bin:/bin')
        env.pop('XDG_DATA_HOME', None)
        if custom: env['XDG_DATA_HOME']=str(data)
        state = data / ('Студия/Game- One' if custom else 'godot/app_userdata/Проверка запуска')
    env.pop('GODOT_AGENT_GODOT_BIN', None)
    endpoint = state / 'http_endpoint.json'
    http = build_opener(ProxyHandler({}))

    def request(path, data=None):
        token = (state / 'godot_agent_token.txt').read_text('utf-8').strip()
        req = Request('http://127.0.0.1:5000'+path, None if data is None else json.dumps(data).encode(),
                      headers={'X-Agent-Token': token, 'Content-Type': 'application/json'})
        with http.open(req, timeout=5) as response: return json.load(response)

    cmd = [godot, '--headless', '--path', str(project)]
    imported = subprocess.run([*cmd, '--import'], cwd=tmp_path, env=env, capture_output=True, timeout=45, check=True)
    assert b'Case mismatch' not in imported.stdout + imported.stderr
    first_token = None
    for source, command in [('panel', [*cmd, '--script', 'res://launch.gd']), ('standalone', [str(exe)])]:
        with (tmp_path / (source+'.log')).open('w+b') as log:
            proc = subprocess.Popen(command, cwd=tmp_path, env=env, stdout=log, stderr=log)
            try:
                end = time.monotonic() + 45
                while not endpoint.exists() and time.monotonic() < end:
                    if proc.poll() is not None and (source == 'standalone' or proc.returncode): break
                    time.sleep(.1)
                if not endpoint.exists():
                    log.seek(0); pytest.fail(f'{source} did not start: '+log.read().decode('utf-8','replace')[-2000:])
                server_pid = json.loads(endpoint.read_text('utf-8'))['pid']
                assert type(server_pid) is int and server_pid > 0 and not _process_exited(server_pid)
                assert request('/health')['ok']
                with pytest.raises(BlockingIOError):
                    with lease(addon, exclusive=True):
                        pytest.fail('Installed HTTP server did not hold its installation lease')
                assert Path(request('/init', {})['project_root']) == project
                if os.name!='nt':
                    assert (state/'http_endpoint.json').stat().st_mode & 0o077 == 0
                    assert (state/'godot_agent_token.txt').stat().st_mode & 0o077 == 0
                token = (state / 'godot_agent_token.txt').read_bytes()
                if first_token is None: first_token = token
                elif token != first_token: pytest.fail('The standalone launcher replaced the panel token')
                answer = request('/tools/call', {'name':'read', 'args':{'path':'res://marker.txt'}})
                assert answer['ok'] and 'startup fixture' in str(answer['result']), answer
                invalid = project / 'nested' / 'syntax_fixture.py'
                invalid.parent.mkdir(exist_ok=True)
                invalid.write_bytes(b'\ndef bad(:\n')
                checked = request('/tools/call', {'name':'verify', 'args':{'path':'res://nested/syntax_fixture.py'}})
                assert checked['ok'] and checked['result']['checked'] is True, checked
                assert checked['result']['problems'] == [
                    'python syntax: invalid syntax (res://nested/syntax_fixture.py, line 2)'], checked
                # Exercise the packaged API decoder, not merely source imports/startup.
                if source == 'panel':
                    script = project / 'freshness_fixture.gd'
                    assert not script.exists()
                    try:
                        script.write_text('extends Node\nfunc sentinel_before():\n\treturn 1\n')
                        found = request('/tools/call', {'name':'ask', 'args':{'query':'sentinel_before'}})
                        assert found['ok'] and 'freshness_fixture.gd' in str(found['result']), found
                        script.write_text('extends Node\nfunc sentinel_after():\n\treturn 2\n')
                        changed = request('/tools/call', {'name':'ask', 'args':{'query':'sentinel_after'}})
                        assert changed['ok'] and 'freshness_fixture.gd' in str(changed['result']), changed
                        assert 'sentinel_before' not in str(changed['result'])
                        script.unlink()
                        deleted = request('/tools/call', {'name':'ask', 'args':{'query':'sentinel_after'}})
                        assert deleted['ok'] and 'freshness_fixture.gd' not in str(deleted['result']), deleted
                    finally:
                        script.unlink(missing_ok=True)
                    classes = {'SyntheticAPI': {'description': 'API fixture ' * 100_000}}
                    raw = json.dumps(classes).encode()
                    assert len(raw) > 1_000_000
                    updated = request('/project/update_api_cache', dict(
                        classes_gzip_base64=base64.b64encode(gzip.compress(raw)).decode(),
                        godot_version='synthetic-installed-cache'))
                    assert updated['classes_count'] == 1
                status = request('/project/api_cache_status', {})
                assert status == dict(has_cache=True, cached_version='synthetic-installed-cache')
                assert (project / 'marker.txt').read_text('utf-8') == 'startup fixture'
            finally:
                if endpoint.exists(): request('/server/shutdown', {})
                try: proc.wait(timeout=15)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()
            stopped = _wait_for_shutdown(addon, endpoint, server_pid)
            print(json.dumps(dict(source=source, launcher_pid=proc.pid, shutdown=stopped), sort_keys=True))
            assert proc.returncode == 0 and not endpoint.exists()
            with lease(addon, exclusive=True):
                pass
            if source == 'panel':
                log.seek(0); output=log.read()
                assert b'Case mismatch' not in output and b'SCRIPT ERROR' not in output, output


@pytest.mark.needs_live
def test_installed_server_startup_series(tmp_path):
    """Measure ten fresh-state starts and ten reused-state starts of the installed candidate."""
    supplied = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not supplied or not Path(supplied).is_file():
        pytest.skip('requires the installed native server candidate')
    binary = Path(supplied)
    binary_sha = hashlib.sha256(binary.read_bytes()).hexdigest()
    project = tmp_path / 'startup project with spaces'
    project.mkdir()
    (project / 'project.godot').write_bytes(
        b'config_version=5\n[application]\nconfig/name="Startup measurements"\n')
    (project / 'fixture.bin').write_bytes(b'startup fixture\r\n\x00\xff')
    before = {p.relative_to(project).as_posix(): p.read_bytes() for p in project.rglob('*') if p.is_file()}
    state_root = tmp_path / 'external state with spaces'
    env = dict(os.environ, GODOT_AGENT_CONFIG_DIR=str(tmp_path / 'external config'))
    if os.name == 'nt':
        env.update(APPDATA=str(tmp_path / 'roaming'), LOCALAPPDATA=str(tmp_path / 'local'))
        env['PATH'] = str(Path(os.environ['SystemRoot']) / 'System32')
    else:
        home = tmp_path / 'home'
        env.update(HOME=str(home), XDG_DATA_HOME=str(tmp_path / 'data'),
                   XDG_STATE_HOME=str(tmp_path / 'state'), PATH='/usr/bin:/bin')
    opener = build_opener(ProxyHandler({}))

    def one_start(group, index, state):
        state.mkdir(parents=True, exist_ok=True)
        endpoint = state / 'http_endpoint.json'
        assert not endpoint.exists()
        log_path = tmp_path / f'{group}-{index:02d}.log'
        started = time.perf_counter()
        with log_path.open('w+b') as log:
            proc = subprocess.Popen(
                [str(binary), '--project', str(project), '--state', str(state), '--port', '0'],
                cwd=tmp_path, env=env, stdout=log, stderr=log)
            process_ms = (time.perf_counter() - started) * 1000
            try:
                deadline = started + 60
                owner = None
                while time.perf_counter() < deadline:
                    if endpoint.is_file():
                        try:
                            owner = json.loads(endpoint.read_text('utf-8'))
                        except (OSError, json.JSONDecodeError):
                            owner = None
                        if owner:
                            break
                    if proc.poll() is not None:
                        break
                    time.sleep(.025)
                if not owner:
                    log.seek(0)
                    pytest.fail(f'{group} start {index} did not publish an endpoint: '
                                + log.read().decode('utf-8', 'replace')[-3000:])
                endpoint_ms = (time.perf_counter() - started) * 1000
                assert owner.get('host') == '127.0.0.1' and 1024 <= int(owner['port']) <= 65535, owner
                token = (state / 'godot_agent_token.txt').read_text('utf-8').strip()
                assert token
                base = f"http://127.0.0.1:{owner['port']}"

                def request(path, payload=None):
                    data = None if payload is None else json.dumps(payload).encode('utf-8')
                    req = Request(base + path, data, headers={
                        'X-Agent-Token': token, 'Content-Type': 'application/json'})
                    with opener.open(req, timeout=15) as response:
                        return json.load(response)

                assert request('/health')['ok']
                init_started = time.perf_counter()
                initialized = request('/init', {})
                init_ms = (time.perf_counter() - init_started) * 1000
                assert initialized['ok'] and Path(initialized['project_root']) == project, initialized
                stopped = request('/server/shutdown', {})
                assert stopped['ok'], stopped
                assert proc.wait(timeout=30) == 0
                assert not endpoint.exists()
                return dict(process_ms=process_ms, endpoint_ms=endpoint_ms, init_ms=init_ms)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=15)

    samples = {'cold': [], 'repeat': []}
    for index in range(10):
        samples['cold'].append(one_start('cold', index, state_root / 'cold' / f'run-{index:02d}'))
    repeated_state = state_root / 'repeat'
    for index in range(10):
        samples['repeat'].append(one_start('repeat', index, repeated_state))

    assert binary.is_file() and hashlib.sha256(binary.read_bytes()).hexdigest() == binary_sha
    assert {p.relative_to(project).as_posix(): p.read_bytes()
            for p in project.rglob('*') if p.is_file()} == before
    summary = {
        'sha256': binary_sha,
        'groups': {
            group: {
                metric: {
                    'samples_ms': [round(sample[metric], 3) for sample in values],
                    'median_ms': round(statistics.median(sample[metric] for sample in values), 3),
                }
                for metric in ('process_ms', 'endpoint_ms', 'init_ms')
            }
            for group, values in samples.items()
        },
    }
    report = json.dumps(summary, sort_keys=True)
    print('INSTALLED_SERVER_STARTUP_SERIES=' + report)
    summary_path = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        with Path(summary_path).open('a', encoding='utf-8') as output:
            output.write('\n### Installed server startup series\n\n')
            output.write('Cold = ten fresh external state directories; repeat = ten starts reusing one initialized state. '
                         'OS file-cache state is not manipulated.\n\n')
            output.write('```json\n' + json.dumps(summary, indent=2, sort_keys=True) + '\n```\n')
