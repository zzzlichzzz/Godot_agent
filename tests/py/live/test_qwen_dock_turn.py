"""Drive the real dock through a failed read continuation and a late reply during ＋."""
import configparser
import json
import os
from pathlib import Path
import subprocess
from threading import Thread
import time
from types import SimpleNamespace

import pytest
from flask import request
from werkzeug.serving import make_server

from .test_ui_bugs_live import _find_godot, isolated_native_project


PROBE = '''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 10000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.05).timeout
    return check.call()
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return p._link and p._start_screen and not p._link.is_inflight() and not p._is_network_busy):
        get_tree().quit(2);return
    p._request_chats("new", {"site_id":"qwen"})
    if not await until(func(): return p._current_chat_id!="" and p.get_node("VBoxContainer").visible):
        get_tree().quit(3);return
    var original: String = p._current_chat_id
    if not await until(func(): return p._chat_select.allow_reselect and p._chat_select.selected >= 0 and not p._link.is_inflight()):
        get_tree().quit(10);return
    p._chat_select.item_selected.emit(p._chat_select.selected)
    if not await until(func(): return FileAccess.file_exists("user://opened-current") and p.get_node("VBoxContainer").visible):
        get_tree().quit(11);return
    p.input_field.text = "user question"
    p.send_button.pressed.emit()
    var view = p._view._chat_container
    if not await until(func(): return view.find_child("Choices",true,false)!=null):
        get_tree().quit(4);return
    view.find_child("Choices",true,false).get_child(0).pressed.emit()
    if not await until(func(): return not p._is_network_busy and p.input_field.text=="user question"):
        get_tree().quit(5);return
    p.input_field.text += " edited"
    p.send_button.pressed.emit()
    if not await until(func(): return FileAccess.file_exists("user://third-dispatched")):
        get_tree().quit(6);return
    p._bar_btn_new.pressed.emit()
    var sites = p._start_screen._sites_list
    if not await until(func(): return p._start_screen.visible and p._start_screen._sites_view.visible and sites.get_children().any(func(b): return b is Button and "qwen" in b.text.to_lower())):
        get_tree().quit(7);return
    for site in sites.get_children():
        if site is Button and "qwen" in site.text.to_lower():
            site.pressed.emit(); break
    if not await until(func(): return original!=p._current_chat_id and p.get_node("VBoxContainer").visible):
        get_tree().quit(8);return
    if p.input_field.text!="" or p._chat_drafts.get(original)!="user question edited" or view.find_child("Choices",true,false):
        get_tree().quit(9);return
    get_tree().quit()
'''


@pytest.fixture
def dock_http(isolated_native_project, monkeypatch):
    from python.channels.http.app import create_app

    godot = _find_godot()
    if not godot: pytest.skip('Godot editor required')
    project, env, _ = isolated_native_project
    settings = project/'project.godot'; enabled = settings.read_text('utf-8')
    settings.write_text(enabled.split('[editor_plugins]')[0], 'utf-8')
    cmd = [godot, '--headless', '--path', str(project)]
    subprocess.run([*cmd, '--import'], env=env, capture_output=True, timeout=65, check=True)
    state = Path(env['APPDATA' if os.name=='nt' else 'XDG_DATA_HOME'])/'bug-register-probe'
    state.mkdir(exist_ok=True, parents=True)
    (state/'godot_agent_token.txt').write_text('SYNTHETIC-QWEN-PANEL-FIXTURE', 'utf-8')
    # This source-only fixture has no updater EXE; test updater IO separately.
    config = configparser.ConfigParser()
    config.read(project/'addons/godot_agent/plugin.cfg', encoding='utf-8')
    (state/'godot_agent_update_check.json').write_text(json.dumps(dict(
        current_version=config['plugin']['version'].strip('"'), checked_at=int(time.time()),
        has_update=False)), 'utf-8')
    app = create_app(project, state); refs = app.extensions['native_references']
    driver = SimpleNamespace(current_url='about:blank', current_window_handle='test', execute_script=lambda *a: True)
    monkeypatch.setattr(refs.state, 'wait_driver', lambda *a, **kw: driver)
    monkeypatch.setattr(refs.routes, '_navigate', lambda _, url: setattr(driver, 'current_url', url) or True)
    monkeypatch.setattr(app.extensions['godot_session'].gateway, 'current_driver', lambda: driver)

    def run_probe(script, *after_restart, capture=False):
        with make_server('127.0.0.1', 0, app, threaded=True) as server:
            link = project/'addons/godot_agent/editor/native/agent_server.gd'
            link.write_text(link.read_text('utf-8').replace('127.0.0.1:5000', f'127.0.0.1:{server.server_port}'), 'utf-8')
            probe = project/'addons/entry_probe'; probe.mkdir()
            (probe/'plugin.cfg').write_text('[plugin]\nname="Turn probe"\nscript="check.gd"\n', 'utf-8')
            settings.write_text(enabled, 'utf-8')
            thread=Thread(target=server.serve_forever); thread.start()
            flags = ['--rendering-method', 'gl_compatibility'] if capture else ['--headless']
            try:
                for index, source in enumerate((script, *after_restart)):
                    (probe/'check.gd').write_text(source, 'utf-8')
                    run=subprocess.run([godot, *flags, '--path', str(project), '--editor'], env=env, capture_output=True, timeout=65)
                    log=(run.stdout+run.stderr).decode('utf-8', errors='replace')
                    name = f'dock-probe-{index}.log' if index else 'dock-probe.log'
                    (project.parent / name).write_text(log, 'utf-8')
                    assert run.returncode==0 and 'SCRIPT ERROR' not in log, (run.returncode,log)
            except subprocess.TimeoutExpired as error:
                log = ((error.stdout or b'') + (error.stderr or b'')).decode('utf-8', errors='replace')
                pytest.fail('Godot probe timed out:\n' + log)
            finally: server.shutdown(); thread.join()

    return app, project, state, driver, run_probe


@pytest.mark.needs_live
def test_error_restores_original_and_plus_releases_wait(dock_http, monkeypatch):
    from python.kernel.errors import AppError
    app, _, state, driver, run_probe = dock_http
    with app.extensions['native_references'].scope():
        from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    calls, events = [], []

    def send(self, prompt, cancel_cb, **kw):
        calls.append(prompt)
        if len(calls)==1:
            driver.current_url='https://chat.qwen.ai/c/panel-test'
            return {'text':'read?', 'action':{'action':'list_files','arguments':{'max_entries':2}}}
        if len(calls)==2: raise AppError('unavailable', 'Qwen error', details={'retry_prompt':True})
        (state/'third-dispatched').touch(); deadline=time.monotonic()+12
        while not cancel_cb() and time.monotonic()<deadline: time.sleep(.02)
        assert cancel_cb()
        return {'text':'late read', 'action':{'action':'list_files'}}

    monkeypatch.setattr(BrowserBackend, 'send', send)
    @app.after_request
    def observe(response):
        if request.path=='/chats/open' and not response.json['history_only']: (state/'opened-current').touch()
        if request.path in ('/chat', '/chat/read/decision', '/chat/stop', '/sites/list', '/chats/new'):
            events.append((request.path, request.json.get('turn_id'), response.status_code))
        return response

    run_probe(PROBE)
    assert len(calls)==3 and calls[0].endswith('user question') and calls[2].endswith('user question edited')
    stop, = [key for path,key,_ in events if path=='/chat/stop']
    end=events.index(('/chat',stop,409))
    assert [p for p,_,_ in events[end+1:] if p in ('/sites/list','/chats/new')]==['/sites/list','/chats/new']
    assert app.extensions['godot_session'].ticket is None


@pytest.mark.needs_live
def test_thirty_turns_across_two_chats_preserve_drafts_without_duplicate_sends(dock_http, monkeypatch):
    app, project, state, driver, run_probe = dock_http
    with app.extensions['native_references'].scope():
        from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    sent, turns, created, opened, stops, decisions, previews = [], [], [], [], [], [], []

    @app.before_request
    def record_turn():
        if request.path == '/chat':
            turns.append(request.json)
        elif request.path == '/chat/stop':
            stops.append(request.json['turn_id'])
        elif request.path == '/chat/confirm_action':
            decisions.append(request.json)

    def send(self, prompt, cancel_cb, **kw):
        i = len(sent)
        sent.append(prompt)
        driver.current_url = 'https://chat.qwen.ai/c/panel-' + turns[-1]['chat_id']
        if i == 7:
            (state/'turn-running').touch()
            deadline = time.monotonic() + 12
            while not cancel_cb() and time.monotonic() < deadline:
                time.sleep(.02)
            assert cancel_cb()
            return {'text': 'late answer'}
        if i in (4, 21):
            return dict(text='Preview', action=dict(action='create_file', path='res://never.gd', content='extends Node\n'))
        return {'text': f'answer-{i}'}

    monkeypatch.setattr(BrowserBackend, 'send', send)

    @app.after_request
    def observe(response):
        if request.path == '/chats/new' and response.status_code == 200:
            created.append(response.json['current_id'])
        elif request.path == '/chats/open' and response.status_code == 200:
            opened.append(request.json.get('id'))
        elif request.path == '/chat' and response.json.get('pending_action'):
            previews.append(response.json['preview'])
        return response

    probe = '''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 20000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.05).timeout
    return check.call()
func ready(p) -> bool:
    return p._link != null and p._start_screen != null and not p._link.is_inflight() and not p._is_network_busy
func select_chat(p, id: String) -> bool:
    for idx in p._chat_select.item_count:
        if p._chat_select.get_item_metadata(idx) == id:
            p._chat_select.select(idx)
            p._chat_select.item_selected.emit(idx)
            return true
    return false
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return ready(p)):
        push_error("Dock did not become ready"); get_tree().quit(2); return
    var ids := []
    var start := FIRST_TURN
    if start == 0:
        for n in 2:
            p._on_start_new_chat("qwen")
            if not await until(func(): return ready(p) and p._current_chat_id != "" and not ids.has(p._current_chat_id)):
                push_error("Chat did not open"); get_tree().quit(3); return
            ids.append(p._current_chat_id)
        var saved := FileAccess.open("user://probe-ids", FileAccess.WRITE)
        saved.store_var(ids); saved.close()
    else:
        ids = FileAccess.open("user://probe-ids", FileAccess.READ).get_var()
    var drafts := {}
    for i in range(start, start + 15):
        var target: String = ids[i % 2]
        if i == 15:
            p._request_chats("open", {"id":target})
        else:
            var leaving: String = p._current_chat_id
            # Use the cancelled prompt as-is; finish both drafts before closing the editor.
            if i != 8:
                drafts[leaving] = "" if i in [14, 29] else "unsent-%s-%02d" % [leaving, i]
                p.input_field.text = drafts[leaving]
            if not select_chat(p, target):
                push_error("Chat missing from list"); get_tree().quit(5); return
        if not await until(func(): return ready(p) and p._current_chat_id == target and not p.send_button.disabled):
            push_error("Switch timed out: %d" % i); get_tree().quit(6); return
        if p.input_field.text != drafts.get(target, "") or p._has_pending_action() or p.has_meta("confirm_identity"):
            push_error("Wrong draft or preview: %d" % i); get_tree().quit(7); return
        var prompt := "turn-%02d-%s" % [i, target]
        p.input_field.text = prompt
        p.send_button.pressed.emit()
        if i == 7:
            if not await until(func(): return FileAccess.file_exists("user://turn-running") and p.send_button.text == p._t("stop_btn")):
                get_tree().quit(10); return
            p.send_button.pressed.emit()
        if i in [4, 21]:
            if not await until(func(): return p._has_pending_action() and not p.reject_button.disabled):
                get_tree().quit(11); return
            if FileAccess.file_exists("res://never.gd"): get_tree().quit(12); return
            p.reject_button.pressed.emit()
        if not await until(func(): return ready(p)):
            push_error("Turn %d did not finish" % i); get_tree().quit(8); return
        drafts[target] = prompt if i == 7 else ""
        if p.input_field.text != drafts[target] or p._has_pending_action():
            push_error("Turn %d left a stale draft or confirmation" % i); get_tree().quit(9); return
    get_tree().quit()
'''
    run_probe(probe.replace('FIRST_TURN', '0'), probe.replace('FIRST_TURN', '15'))
    assert len(created) == len(set(created)) == 2
    assert opened == created * 15 == [row['chat_id'] for row in turns]
    assert len(sent) == len({row['turn_id'] for row in turns if row['turn_id']}) == 30
    assert stops == [turns[7]['turn_id']]
    for i, row in enumerate(turns):
        assert row['prompt'] == f'turn-{i:02d}-{created[i % 2]}'
        assert sent[i].endswith(row['prompt'])
    assert len(decisions) == len(previews) == 2 and not (project/'never.gd').exists()
    for chat, body, plan in zip(created, decisions, previews):
        assert body['chat_id'] == chat and body['approved'] is False
        assert (body['plan_id'], body['digest']) == (plan['plan_id'], plan['digest'])
    history = json.loads((state/'agent_chats.json').read_text('utf-8'))
    assert {c['id'] for c in history} == set(created)
    for chat in history:
        rows = chat['transcript']
        assert [row['text'] for row in rows if row['role'] == 'user'] == [
            row['prompt'] for i, row in enumerate(turns) if i != 7 and row['chat_id'] == chat['id']]
        assert all(row['text'] != 'late answer' for row in rows)


@pytest.mark.needs_live
def test_committed_history_restores_validated_rollback_target_after_editor_restart(dock_http, monkeypatch):
    app, project, state, driver, run_probe = dock_http
    unrelated = project / 'history-unrelated.txt'
    unrelated.write_bytes(b'keep-unrelated')
    with app.extensions['native_references'].scope():
        from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    sent, confirmations, rollback_requests = [], [], []

    def send(self, prompt, cancel_cb, **kw):
        sent.append(prompt)
        if 'commit proof' in prompt:
            driver.current_url = 'https://chat.qwen.ai/c/receipt-commit'
            return dict(text='Commit preview', action=dict(
                action='create_file', path='res://proof.txt', content='proof content\n'))
        if 'reject proof' in prompt:
            driver.current_url = 'https://chat.qwen.ai/c/receipt-reject'
            return dict(text='Rejected preview', action=dict(
                action='create_file', path='res://refused.gd', content='extends Node2D\n'))
        return dict(text='Commit follow-up complete.')

    monkeypatch.setattr(BrowserBackend, 'send', send)

    @app.before_request
    def record_rollback():
        if request.path in ('/chat/rollback/preview', '/chat/rollback'):
            rollback_requests.append((request.path, request.json.get('entry_id')))

    @app.after_request
    def record_confirm(response):
        if request.path == '/chat/confirm_action' and response.status_code == 200:
            confirmations.append(response.get_json())
        return response

    first = '''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 20000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.05).timeout
    return check.call()
func ready(p) -> bool:
    return p._link != null and not p._link.is_inflight() and not p._is_network_busy
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return ready(p)):
        get_tree().quit(2); return
    if FileAccess.file_exists("res://proof.txt"):
        get_tree().quit(17); return
    var uid_before_exists := FileAccess.file_exists("res://import_control.gd.uid")
    if not uid_before_exists or FileAccess.file_exists("res://proof.txt.uid"):
        get_tree().quit(22); return
    var uid_before_hex := FileAccess.get_file_as_bytes("res://import_control.gd.uid").hex_encode() if uid_before_exists else ""
    p._on_start_new_chat("qwen")
    if not await until(func(): return ready(p) and p._current_chat_id != ""):
        get_tree().quit(3); return
    var committed_chat: String = p._current_chat_id
    p.input_field.text = "commit proof"
    p.send_button.pressed.emit()
    if not await until(func(): return p._has_pending_action() and not p.confirm_button.disabled):
        get_tree().quit(4); return
    p.confirm_button.pressed.emit()
    if not await until(func(): return ready(p) and FileAccess.file_exists("res://proof.txt")):
        get_tree().quit(5); return
    var receipt := ""
    for card in p._view._chat_container.get_children():
        if card is AgentMessageCard and card.rollback_entry_id != "":
            receipt = card.rollback_entry_id
    if receipt == "": get_tree().quit(6); return
    p._on_start_new_chat("qwen")
    if not await until(func(): return ready(p) and p._current_chat_id != "" and p._current_chat_id != committed_chat):
        get_tree().quit(7); return
    var rejected_chat: String = p._current_chat_id
    p.input_field.text = "reject proof"
    p.send_button.pressed.emit()
    if not await until(func(): return p._has_pending_action() and not p.reject_button.disabled):
        get_tree().quit(8); return
    p.reject_button.pressed.emit()
    if not await until(func(): return ready(p) and not p._has_pending_action()):
        get_tree().quit(9); return
    if FileAccess.file_exists("res://refused.gd"):
        get_tree().quit(10); return
    var saved := FileAccess.open("user://receipt-chats", FileAccess.WRITE)
    saved.store_var([committed_chat, rejected_chat, receipt, uid_before_exists, uid_before_hex]); saved.close()
    get_tree().quit()
'''
    reopened = '''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 20000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.05).timeout
    return check.call()
func ready(p) -> bool:
    return p._link != null and not p._link.is_inflight() and not p._is_network_busy
func receipt_card(p, entry_id: String):
    for card in p._view._chat_container.get_children():
        if card is AgentMessageCard and card.rollback_entry_id == entry_id and card.rollback_btn.visible:
            return card
    return null
func history_agent_loaded(p, chat_id: String, expected: String) -> bool:
    if not ready(p) or p._current_chat_id != chat_id: return false
    for item in p._view._chat_container.get_children():
        if item is AgentMessageCard and item.content.text.contains(expected): return true
    return false
func rejected_history_loaded(p, chat_id: String) -> bool:
    return history_agent_loaded(p, chat_id, "Rejected preview")
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return ready(p)):
        get_tree().quit(2); return
    var source = FileAccess.open("user://receipt-chats", FileAccess.READ)
    var saved: Array = source.get_var(); source.close()
    var committed_chat: String = saved[0]
    var rejected_chat: String = saved[1]
    var receipt: String = saved[2]
    var uid_before_exists: bool = saved[3]
    var uid_before_hex: String = saved[4]
    var stale_file := FileAccess.open("res://proof.txt", FileAccess.WRITE)
    if stale_file == null:
        get_tree().quit(11); return
    stale_file.store_string("different proof\n"); stale_file.close()
    p._request_chats("open", {"id":committed_chat})
    if not await until(func(): return history_agent_loaded(p, committed_chat, "Commit preview")):
        get_tree().quit(3); return
    for item in p._view._chat_container.get_children():
        if item is AgentMessageCard and (item.rollback_entry_id != "" or item.rollback_btn.visible):
            get_tree().quit(12); return
    var restore_file := FileAccess.open("res://proof.txt", FileAccess.WRITE)
    if restore_file == null:
        get_tree().quit(13); return
    restore_file.store_buffer(PackedByteArray([112, 114, 111, 111, 102, 32, 99, 111, 110, 116, 101, 110, 116, 10]))
    restore_file.close()
    var sidecar := FileAccess.open("res://proof.txt.uid", FileAccess.WRITE)
    sidecar.store_buffer(PackedByteArray([117, 105, 100, 58, 47, 47, 102, 111, 114, 101, 105, 103, 110, 10]))
    sidecar.close()
    p._request_chats("open", {"id":committed_chat})
    if not await until(func(): return history_agent_loaded(p, committed_chat, "Commit preview")):
        get_tree().quit(19); return
    for item in p._view._chat_container.get_children():
        if item is AgentMessageCard and (item.rollback_entry_id != "" or item.rollback_btn.visible):
            get_tree().quit(20); return
    DirAccess.remove_absolute(ProjectSettings.globalize_path("res://proof.txt.uid"))
    p._request_chats("open", {"id":committed_chat})
    if not await until(func(): return ready(p) and p._current_chat_id == committed_chat and receipt_card(p, receipt) != null):
        get_tree().quit(14); return
    var card = receipt_card(p, receipt)
    if card == null:
        get_tree().quit(4); return
    var proof_bytes := FileAccess.get_file_as_bytes("res://proof.txt")
    if proof_bytes.hex_encode() != "70726f6f6620636f6e74656e740a":
        get_tree().quit(10); return
    card.rollback_btn.pressed.emit()
    if not await until(func(): return p._view._question_cards.has("rollback")):
        get_tree().quit(5); return
    if not FileAccess.file_exists("res://proof.txt"):
        get_tree().quit(6); return
    var question: Control = p._view._question_cards["rollback"]
    var choices: HFlowContainer = question.get_child(0).get_child(2)
    (choices.get_child(0) as Button).pressed.emit()
    if not await until(func(): return ready(p) and not FileAccess.file_exists("res://proof.txt")):
        get_tree().quit(7); return
    var uid_after_exists := FileAccess.file_exists("res://import_control.gd.uid")
    print("ROLLBACK UID before=", uid_before_exists, " after=", uid_after_exists,
        " before_hex=", uid_before_hex,
        " after_hex=", FileAccess.get_file_as_bytes("res://import_control.gd.uid").hex_encode() if uid_after_exists else "")
    if uid_after_exists != uid_before_exists:
        get_tree().quit(15); return
    if uid_before_exists and FileAccess.get_file_as_bytes("res://import_control.gd.uid").hex_encode() != uid_before_hex:
        get_tree().quit(16); return
    if FileAccess.file_exists("res://proof.txt.uid"):
        get_tree().quit(21); return
    if FileAccess.get_file_as_bytes("res://history-unrelated.txt").hex_encode() != "6b6565702d756e72656c61746564":
        get_tree().quit(18); return
    p._request_chats("open", {"id":rejected_chat})
    if not await until(func(): return rejected_history_loaded(p, rejected_chat)):
        get_tree().quit(8); return
    for item in p._view._chat_container.get_children():
        if item is AgentMessageCard and (item.rollback_entry_id != "" or item.rollback_btn.visible):
            get_tree().quit(9); return
    get_tree().quit()
'''
    run_probe(first, reopened)

    assert len(confirmations) == 2
    committed, rejected = confirmations
    assert committed['state'] == 'COMMITTED' and committed['history_entry_id'] == committed['entry_id']
    assert rejected['state'] == 'REJECTED' and not rejected.get('history_entry_id')
    suffixes = [prompt.split('=== CURRENT REQUEST (answer it directly) ===\n')[-1] for prompt in sent]
    assert len(suffixes) == 3 and all(suffixes), suffixes
    assert suffixes.count('commit proof') == 1 and suffixes.count('reject proof') == 1
    assert sum('Результат подтверждённого шага' in suffix for suffix in suffixes) == 1
    history = json.loads((state/'agent_chats.json').read_text('utf-8'))
    committed_rows = next(chat['transcript'] for chat in history if chat['title'] == 'commit proof')
    rejected_rows = next(chat['transcript'] for chat in history if chat['title'] == 'reject proof')
    assert [row['receipt_entry_id'] for row in committed_rows if 'receipt_entry_id' in row] == [committed['entry_id']]
    assert all('receipt_entry_id' not in row for row in rejected_rows)
    assert rollback_requests == [
        ('/chat/rollback/preview', committed['entry_id']),
        ('/chat/rollback', committed['entry_id']),
    ]
    assert not (project/'proof.txt').exists() and not (project/'refused.gd').exists()
    assert (project/'history-unrelated.txt').read_bytes() == b'keep-unrelated'
