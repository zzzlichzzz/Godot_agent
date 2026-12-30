"""Drive the real dock with deterministic replies at the navigation boundary."""
import pytest
from flask import jsonify, request

from .test_composer_button import START
from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project

pytestmark = pytest.mark.needs_live


@pytest.mark.parametrize('end', ['done', 'stop', 'failure', 'transport', 'broken', 'stale', 'different', 'stale_failure'])
def test_plan_replies_keep_the_originating_view_and_release_controls(dock_http, end):
    app, _, _, _, run = dock_http

    @app.before_request
    def isolate_plan():
        if request.path in ('/chat/plan/step', '/chat/plan/stop', '/chat/confirm_action'):
            return jsonify(ok=True, done=True, index=0)

    run(START + '''
    var end = "''' + end + '''"
    var view = p._view._chat_container
    p._pending.offer(p, "plan", {"action":"plan"})
    p._send_confirm_request(false)
    if not require(p._request.kind == "confirm", "confirm dispatch"): return
    p.http_request.cancel_request()
    var started = {"plan_started":true, "plan_total":2, "answer":"starting"}
    p.http_request.request_completed.emit(OK, 200, PackedStringArray(), JSON.stringify(started).to_utf8_buffer())
    if not require(p._plan_active and p._request.kind == "plan_step" and p._active_plan_card != null, "first step"): return
    p.http_request.cancel_request()
    var before = view.get_child_count()
    var step = {"index":0, "total":2, "ok":true, "chain_id":"first", "message":"step one"}
    if end in ["stale", "different", "stale_failure"]:
        if end == "different": p._current_chat_id = "other"
        else: p._chat_navigation_generation += 1
        p.input_field.text = "another draft"
    if end in ["failure", "stale_failure"]:
        p.http_request.request_completed.emit(OK, 409, PackedStringArray(), '{"error":"conflict"}'.to_utf8_buffer())
    elif end in ["transport", "broken"]:
        p.http_request.request_completed.emit(HTTPRequest.RESULT_CANT_CONNECT if end == "transport" else OK, 200, PackedStringArray(), "{".to_utf8_buffer())
    else:
        p.http_request.request_completed.emit(OK, 200, PackedStringArray(), JSON.stringify(step).to_utf8_buffer())
    if end in ["stale", "different", "stale_failure"]:
        if not require(p._request.kind == "" and view.get_child_count() == before and p.input_field.text == "another draft", "late step crossed views"): return
    if end in ["done", "stop"]:
        if not require(p._request.kind == "plan_step" and p._plan_chain_id == "first", "second step"): return
        p.http_request.cancel_request()
        step.merge({"index":1, "done":end == "done", "stopped":end == "stop"}, true)
        p.http_request.request_completed.emit(OK, 200, PackedStringArray(), JSON.stringify(step).to_utf8_buffer())
    if not require(not p._plan_active and not p._is_network_busy and p._active_plan_card == null, "plan left active"): return
    if not require(p.input_field.editable and not p._plan_stop_button.visible, "plan controls"): return
    get_tree().quit()
''')
