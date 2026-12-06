"""Onefile boundary: inert scripted-scene preparation, consent, guards and rollback."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import pytest

from tests.py.live.test_installed_restart_rollback import NoRedirect, physical
from tests.py.panel_tf.test_control_scene_position import set_property
from tests.py.panel_tf.test_scripted_scene_workflow import GAME, PLAYER, main_scene, scene

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
@pytest.mark.parametrize('mixed',[False,True],ids=['separate-proposals','one-mixed-package'])
def test_installed_scripts_scene_main_scene_and_exact_rollback(tmp_path,mixed):
    supplied = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not supplied or not os.environ.get('GODOT_AGENT_GODOT_BIN'):
        pytest.skip('requires the supplied native executable and real Godot')
    project = tmp_path/'temporary project с пробелом'
    addon = project/'addons/renamed Godot Agent'
    binary = addon/'python/dist'/Path(supplied).name
    binary.parent.mkdir(parents=True)
    shutil.copy2(supplied, binary)
    sha = hashlib.sha256(Path(supplied).read_bytes()).digest()
    assert hashlib.sha256(binary.read_bytes()).digest() == sha
    shutil.copyfile(ROOT/'plugin.cfg', addon/'plugin.cfg')
    (project/'project.godot').write_bytes(b'config_version=5\n[application]\nconfig/name="ScriptedScene"\n')
    (project/'marker.bin').write_bytes(b'user fixture bytes\r\n\x00\xff')
    canary = tmp_path/'SOURCE_WAS_EXECUTED'
    state = tmp_path/'external-profile'
    state.mkdir()
    endpoint = state/'http_endpoint.json'
    env = dict(os.environ, APPDATA=str(tmp_path/'roaming'), LOCALAPPDATA=str(tmp_path/'local'),
               XDG_DATA_HOME=str(tmp_path/'data'), XDG_STATE_HOME=str(tmp_path/'state'),
               GODOT_AGENT_CONFIG_DIR=str(tmp_path/'external-config'), AGENT_PREVIEW_CANARY=str(canary))
    http = build_opener(ProxyHandler({}), NoRedirect())
    owner = None
    base = token = None
    original = physical(project)

    def request(path, payload=None):
        req = Request(base+path, None if payload is None else json.dumps(payload).encode('utf-8'),
                      headers={'X-Agent-Token': token, 'Content-Type': 'application/json'})
        try:
            with http.open(req, timeout=150) as response:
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

    with (tmp_path/'server.log').open('xb') as log:
        proc = subprocess.Popen([str(binary), '--project', str(project), '--state', str(state), '--port', '0'],
                                cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        try:
            deadline = time.monotonic()+80
            while not endpoint.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(.1)
            assert endpoint.is_file(), 'Owned executable did not publish its endpoint: '+str(tmp_path/'server.log')
            owner = json.loads(endpoint.read_text('utf-8'))
            assert owner['host'] == '127.0.0.1' and 1024 <= owner['port'] <= 65535 and owner['port'] != 5000
            base = 'http://127.0.0.1:'+str(owner['port'])
            token = (state/'godot_agent_token.txt').read_text('utf-8').strip()
            assert token
            status, health = request('/health')
            assert status == 200 and health['ok'] and health['write_confirmation_required']
            snapshots = [original]
            receipts = []
            batch = dict(action='transaction', operations=[
                dict(action='create_file', path='res://game.gd', content=GAME),
                dict(action='create_file', path='res://player.gd', content=PLAYER)])
            game_scene = scene()
            game_scene['operations'].extend([
                dict(op='add_node', parent='.', name='UI', type='CanvasLayer'),
                dict(op='add_node', parent='UI', name='ScoreLabel', type='Label'),
                set_property('UI/ScoreLabel', 'position', 'Vector2', [24,18]),
                set_property('UI/ScoreLabel', 'text', 'String', 'Монеты: 0 из 0')])
            actions = [batch, game_scene]
            if mixed:
                actions.append(dict(action='create_scene',scene='res://player.tscn',
                    root=dict(name='Player',type='CharacterBody2D',script='res://player.gd'),operations=[]))
            actions.append(main_scene())
            queued = call('assistant_plan', {'action': dict(action='plan',steps=actions)}) if mixed else None
            for number, action in enumerate(actions):
                before = snapshots[-1]
                plan = queued if mixed else call('assistant_plan', {'action': action})
                assert plan['state'] == 'PREPARED' and physical(project) == before and not canary.exists()
                if mixed:
                    assert plan['batch']['index'] == number+1 and plan['batch']['total'] == len(actions)
                journal = next(state.rglob(plan['plan_id']+'.jsonl'))
                assert journal.stat().st_size > 0
                if number == 1:
                    assert 'без исполнения' in ' '.join(plan['warnings'])
                    expected = json.loads(journal.read_text('utf-8').splitlines()[0])['plan']['expected']
                    assert expected['res://player.gd'] == hashlib.sha256(PLAYER.encode()).hexdigest()
                    if not mixed:
                        (project/'player.gd').write_bytes(PLAYER.encode()+b'\n# independent later edit\n')
                        edited = physical(project)
                        call('assistant_confirm', dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True),
                             denied='stale_plan')
                        assert physical(project) == edited and not canary.exists()
                        (project/'player.gd').write_bytes(PLAYER.encode())
                        plan = call('assistant_plan', {'action': action})
                        assert plan['state'] == 'PREPARED' and physical(project) == before
                call('write_apply', dict(plan_id=plan['plan_id'], digest=plan['digest']), denied='denied')
                assert physical(project) == before
                receipt = call('assistant_confirm', dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
                assert receipt['state'] == 'COMMITTED' and not canary.exists()
                receipts.append(receipt)
                snapshots.append(physical(project))
                if mixed:
                    following = call('assistant_turn', dict(text='Never send this to a provider',after={
                        key:receipt[key] for key in ('plan_id','entry_id')}))
                    assert physical(project) == snapshots[-1] and not canary.exists()
                    if number < len(actions)-1:
                        assert following['state'] == 'pending_confirmation', following
                        queued = following['plan']
                    else:
                        assert following['state'] == 'final' and 'Запуск игры' in following['text'], following
            saved = (project/'game.tscn').read_text('utf-8')
            assert 'res://game.gd' in saved and 'res://player.gd' in saved and 'speed = 450.0' in saved
            assert '[connection signal="finished"' in saved and 'method="_on_player_finished"' in saved
            assert 'offset_left = 24.0' in saved and 'offset_top = 18.0' in saved
            assert 'Монеты: 0 из 0' in saved
            assert all('uid=' not in line for line in saved.splitlines() if 'type="Script"' in line)
            assert 'run/main_scene="res://game.tscn"' in (project/'project.godot').read_text('utf-8')
            assert (project/'game.gd').read_bytes() == GAME.encode() and (project/'player.gd').read_bytes() == PLAYER.encode()
            if mixed:
                assert 'res://player.gd' in (project/'player.tscn').read_text('utf-8')
            for index in range(len(receipts)-1, -1, -1):
                receipt = receipts[index]
                rolled = call('assistant_rollback', dict(plan_id=receipt['plan_id'], entry_id=receipt['entry_id']))
                assert rolled['state'] == 'ROLLED_BACK' and physical(project) == snapshots[index]
            assert not canary.exists()
            if mixed:
                # A direct WAL rollback must close even an already-prepared tail.
                note = project/'rollback-note.txt'
                queued = call('assistant_plan', {'action': dict(action='plan', steps=[
                    dict(action='create_file', path='res://rollback-note.txt', content='approved bytes'),
                    dict(action='edit_project_settings', operations=[dict(op='add_input_action', name='rollback_tail')])])})
                receipt = call('assistant_confirm', dict(plan_id=queued['plan_id'], digest=queued['digest'], approved=True))
                after = {key:receipt[key] for key in ('plan_id','entry_id')}
                successor = call('assistant_turn', dict(text='Local queue only', after=after))['plan']
                before = physical(project)
                call('write_rollback', dict(entry_id=receipt['entry_id']))
                assert not note.exists()
                note.write_bytes(b'approved bytes')
                assert physical(project) == before
                call('assistant_confirm', dict(plan_id=successor['plan_id'], digest=successor['digest'], approved=True), denied='conflict')
                call('assistant_turn', dict(text='Local queue only', after=after), denied='conflict')
                assert physical(project) == before and not canary.exists()
        finally:
            try:
                if owner is not None and endpoint.exists() and json.loads(endpoint.read_text('utf-8')) == owner:
                    status, answer = request('/server/shutdown', {})
                    assert status == 200 and answer['ok']
                assert proc.wait(timeout=30) == 0 and not endpoint.exists()
            finally:
                if proc.poll() is None:
                    if os.name == 'nt':
                        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False)
                    else:
                        proc.kill()
                    proc.wait(timeout=15)
    assert hashlib.sha256(binary.read_bytes()).digest() == sha
    assert hashlib.sha256(Path(supplied).read_bytes()).digest() == sha
