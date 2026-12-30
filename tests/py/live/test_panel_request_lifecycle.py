"""Request boundaries in a real dock with a private HTTP listener and project."""
import pytest
from flask import jsonify, request

from .test_composer_button import START
from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


@pytest.mark.needs_live
def test_reinit_refused_before_dispatch_unlocks_and_allows_retry(dock_http):
    app, _, _, _, run = dock_http
    retries = []

    @app.before_request
    def track_refresh():
        if request.path == '/init' and (request.get_json(silent=True) or {}).get('reinit'):
            retries.append(True)
            return jsonify(ok=True)

    run(START + '''
    var http = p.http_request
    p.remove_child(http)  # HTTPRequest.request returns immediately, without a completion signal.
    p._on_reinit_pressed()
    p.add_child(http)
    if not require(not p._is_network_busy and p.input_field.editable and not p.reinit_button.disabled, "refused init left controls busy"): return
    p._on_reinit_pressed()
    if not require(p._is_network_busy and not p.input_field.editable, "retry must dispatch"): return
    if not require(await until(func(): return not p._is_network_busy and p.input_field.editable), "retry never finished"): return
    get_tree().quit()
''')
    assert retries == [True]


@pytest.mark.needs_live
def test_late_progress_and_reply_cannot_complete_a_following_turn(dock_http):
    _, _, _, _, run = dock_http
    run(START + '''
    if not require(await until(func(): return not p._link.is_short_busy()), "short request slot"): return
    p.input_field.text = "first"
    p._on_send_pressed()
    p._on_progress_tick()
    if not require(p._link.is_short_busy(), "first poll started"): return
    var previous = p.http_request.request_completed.get_connections()[0].callable
    p.http_request.cancel_request()
    p.http_request.request_completed.emit(HTTPRequest.RESULT_TIMEOUT, 0, PackedStringArray(), PackedByteArray())
    if not require(p.input_field.text == "first" and not p._is_network_busy, "failed send restored draft"): return
    p.input_field.text = "second"
    p._on_send_pressed()
    p._on_progress_tick()
    var old = JSON.stringify({"active":true, "stream":"stale stream", "answer":"stale answer"}).to_utf8_buffer()
    p._on_progress_response(OK, 200, PackedStringArray(), old)
    previous.call(OK, 200, PackedStringArray(), old)
    if not require(p._is_network_busy and not p._view._live_active and p._pending_chat_prompt == "second", "old completion changed second turn"): return
    p.http_request.cancel_request()
    p.http_request.request_completed.emit(OK, 200, PackedStringArray(), "[]".to_utf8_buffer())
    if not require(not p._is_network_busy and p.input_field.text == "second", "unexpected response must preserve draft"): return
    get_tree().quit()
''')


@pytest.mark.needs_live
def test_stop_for_new_chat_preserves_preview_that_won_the_race(dock_http):
    app, project, _, _, run = dock_http
    confirmations = []

    @app.before_request
    def observe():
        if request.path == '/chat/stop':
            return jsonify(ok=True)
        if request.path == '/chat/confirm_action':
            confirmations.append(request.json)

    run(START + '''
    var origin = p._current_chat_id
    p.input_field.text = "preview"
    p._on_send_pressed()
    p._on_chat_new_pressed()
    if not require(p._request.stopping and p.send_button.disabled, "stopping before new chat"): return
    var body = JSON.stringify({"pending_confirmation":true, "preview":{"plan_id":"p", "digest":"d"},
        "pending_action":{"action":"create_file", "path":"res://never.txt"}}).to_utf8_buffer()
    p.http_request.cancel_request()
    p.http_request.request_completed.emit(OK, 200, PackedStringArray(), body)
    if not require(p._has_pending_action() and not p._is_network_busy and not p._request.stopping, "preview awaiting choice"): return
    if not require(p.get_meta("confirm_identity") == {"plan_id":"p", "digest":"d", "chat_id":origin} and p.get_node("VBoxContainer").visible, "preview owner"): return
    get_tree().quit()
''')
    assert confirmations == [] and not (project / 'never.txt').exists()


@pytest.mark.needs_live
def test_reject_consumes_only_current_identity_and_preserves_finalize(dock_http):
    app, project, _, _, run = dock_http
    confirmations = []

    @app.before_request
    def observe():
        if request.path == '/chat/confirm_action':
            confirmations.append(request.json)
            return jsonify(answer='rejected')

    run(START + '''
    var preview = load(p.get_script().resource_path.get_base_dir() + "/agent_panel_preview.gd")
    var pending = {"action":"create_file", "path":"res://never.txt"}
    var envelope = {"action_id":"prior", "success":false}
    p._pending_scene_finalize_body = envelope.duplicate()
    preview.offer(p, pending, {"preview":{"plan_id":"old", "digest":"old-hash"}})
    var old = p._pending.ticket
    preview.offer(p, pending, {})
    if not require(not p.has_meta("confirm_identity"), "identity survived replacement"): return
    preview.offer(p, pending, {"preview":{"plan_id":"current", "digest":"current-hash"}})
    p._pending.decide(p, old, true)
    if not require(not p._is_network_busy and p._pending_action_active, "old card accepted new preview"): return
    p._on_reject_pressed()
    if not require(not p.has_meta("confirm_identity") and not p._pending_action_active, "rejection kept identity"): return
    if not require(await until(func(): return not p._is_network_busy), "rejection reply"): return
    if not require(p._last_pending_action_type == "" and p._last_pending_action_path == "", "receipt left state"): return
    p._clear_pending_action_state()
    if not require(p._pending_scene_finalize_body == envelope, "pending cleanup lost finalize"): return
    get_tree().quit()
''')
    assert len(confirmations) == 1
    body = confirmations[0]
    assert body['approved'] is False and body['chat_id']
    assert body['plan_id'] == 'current' and body['digest'] == 'current-hash'
    assert not (project / 'never.txt').exists()


@pytest.mark.needs_live
def test_card_retry_keeps_exclusions_and_rejects_obsolete_controls(dock_http):
    app, _, _, _, run = dock_http
    confirmations = []

    @app.before_request
    def observe():
        if request.path == '/chat/confirm_action':
            confirmations.append(request.json)
            return jsonify(answer='synthetic receipt', changed_paths=[])

    run(START + '''
    var preview = load(p.get_script().resource_path.get_base_dir() + "/agent_panel_preview.gd")
    var view = p._view._chat_container
    var pending = {"action":"rename_symbol", "path":"res://never.gd"}
    var data = {"preview":{"plan_id":"p", "digest":"d"}, "pending_action_usages":[{"id":"place"}]}
    preview.offer(p, pending, data)
    var old = view.get_child(-1)
    preview.offer(p, pending, data)
    var card = view.get_child(-1)
    old.find_children("*", "CheckBox", true, false)[0].button_pressed = false
    old.find_children("*", "HFlowContainer", true, false)[0].get_child(2).pressed.emit()
    if not require(not p._view.is_auto_approve() and p._pending.excluded.is_empty() and not p._is_network_busy, "obsolete controls"): return
    card.find_children("*", "CheckBox", true, false)[0].button_pressed = false
    var button = card.find_children("*", "HFlowContainer", true, false)[0].get_child(0)
    var http = p.http_request
    p.remove_child(http)
    button.pressed.emit()
    p.add_child(http)
    if not require(not button.disabled and not card.is_queued_for_deletion() and p.has_meta("confirm_identity"), "refused dispatch blocked retry"): return
    button.pressed.emit()
    if not require(await until(func(): return not p._is_network_busy), "retry completion"): return
    if not require(not p._pending_action_active and p._pending.excluded.is_empty(), "retry state"): return
    get_tree().quit()
''')
    assert len(confirmations) == 1
    assert confirmations[0]['approved'] and confirmations[0]['exclude'] == ['place']
    assert confirmations[0]['plan_id'] == 'p' and confirmations[0]['digest'] == 'd'


@pytest.mark.needs_live
def test_reopened_chat_keeps_receipt_sync_without_sending_old_followup(dock_http):
    app, _, _, _, run = dock_http
    followups = []

    @app.before_request
    def observe():
        if request.path in ('/chat/continue', '/chat/report', '/chat/rename/report'):
            followups.append(request.path)

    run(START + '''
    var view = p._view._chat_container
    for key in ["continuation_request", "report_request", "rename_report_request"]:
        p._pending.offer(p, "create", {"action":"create_file"})
        p._send_confirm_request(false)
        if not require(p._request.kind == "confirm", "dispatch confirm"): return
        p.http_request.cancel_request()
        p._chat_navigation_generation += 1
        var count = view.get_child_count()
        var receipt = {"answer":"previous receipt", "changed_paths":[], "transcript_warning":"old warning"}
        receipt[key] = {"chat_id":p._current_chat_id}
        p.http_request.request_completed.emit(OK, 200, PackedStringArray(), JSON.stringify(receipt).to_utf8_buffer())
        if not require(not p._is_network_busy and p._last_pending_action_type == "", "receipt must finish without followup"): return
        if not require(view.get_child_count() == count, "old receipt displayed in reopened chat"): return
    p._pending.offer(p, "old", {"action":"move_file"})
    p._send_confirm_request(false)
    p.http_request.cancel_request()
    p._chat_navigation_generation += 1
    p._pending.offer(p, "new", {"action":"patch_file"}, {"preview":{"plan_id":"fresh", "digest":"hash"}})
    var current = p._pending.ticket
    p.http_request.request_completed.emit(OK, 200, PackedStringArray(), '{"changed_paths":[]}'.to_utf8_buffer())
    if not require(p._pending.current(p, current) and p.get_meta("confirm_identity").plan_id == "fresh", "late receipt cleared new choice"): return
    get_tree().quit()
''')
    assert followups == []


@pytest.mark.needs_live
def test_finalize_preserves_envelope_for_retry_and_stops_on_terminal_error(dock_http):
    app, _, _, _, run = dock_http
    attempts = []

    @app.before_request
    def finalize():
        if request.path == '/chat/editor_action/result':
            attempts.append(request.json)
            return jsonify(error='synthetic refusal'), 503 if len(attempts) == 1 else 409

    run(START + '''
    var envelope = {"action_id":"synthetic", "success":false}
    p._pending_scene_finalize_body = envelope.duplicate()
    p._send_pending_finalize("scene")
    p._chat_navigation_generation += 1
    if not require(await until(func(): return not p._is_network_busy and p._finalize_retrying.get("scene", false)), "temporary refusal schedules retry"): return
    if not require(p._finalize_body("scene") == envelope and p._has_pending_action(), "lost finalize envelope"): return
    if not require(await until(func(): return not p._is_network_busy and p._finalize_body("scene").is_empty()), "terminal response must clear finalize"): return
    if not require(not p._finalize_retrying.scene and p._finalize_retries.scene == 0, "terminal refusal stops retries"): return
    get_tree().quit()
''')
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert attempts[0]['action_id'] == 'synthetic'
    assert {'allow_addons', 'allow_self_edit', 'project_root', 'user_data_dir', 'addon_dir',
            'rename_unverified', 'rename_mode'} <= attempts[0].keys()


@pytest.mark.needs_live
@pytest.mark.parametrize('navigation', ['p._current_chat_id = "different"', 'p._chat_navigation_generation += 1'])
def test_late_report_does_not_reach_another_chat_or_reopened_view(dock_http, navigation):
    _, _, _, _, run = dock_http
    run(START + '''
    var handlers = preload("res://addons/godot_agent/editor/native/agent_panel_part2.gd")
    var view = p._view._chat_container
    var source := {"chat_id": p._current_chat_id}
    handlers._request_write_report(p, source, false)
    if not require(p._is_network_busy, "report dispatch"): return
    # Deliver the response at the exact navigation boundary, before the next frame.
    p.http_request.cancel_request()
    ''' + navigation + '''
    p.input_field.text = "other draft"
    var count = view.get_child_count()
    var body = JSON.stringify({"answer":"previous chat", "transcript_warning":"previous warning"}).to_utf8_buffer()
    p.http_request.request_completed.emit(OK, 200, PackedStringArray(), body)
    if not require(view.get_child_count() == count, "late report drawn in another chat"): return
    if not require(not p._is_network_busy and p.input_field.text == "other draft", "stale completion damaged new state"): return
    handlers._request_write_report(p, {"chat_id": p._current_chat_id}, false)
    p.http_request.cancel_request()
    p.http_request.request_completed.emit(OK, 200, PackedStringArray(), body)
    if not require(view.get_child_count() > count and not p._is_network_busy, "current report was dropped"): return
    get_tree().quit()
''')
