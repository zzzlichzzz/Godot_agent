"""The API page reflects the installed resolver capability without writing a DNS setting."""
import pytest
from flask import request
from .test_qwen_dock_turn import dock_http, isolated_native_project


@pytest.mark.needs_live
def test_unavailable_dns_is_explained_and_not_saved(dock_http):
    app,_,_,_,run=dock_http;capabilities=[];dns_writes=[]
    @app.after_request
    def observe(response):
        if request.path=='/api/providers':capabilities.append(response.json['dns']['available'])
        if request.path=='/api/settings/set' and 'dns' in request.json:dns_writes.append(True)
        return response
    run('''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    var end := Time.get_ticks_msec()+10000
    while (not p._start_screen or not p._link or p._link.is_inflight()) and Time.get_ticks_msec()<end:
        await get_tree().create_timer(.05).timeout
    var screen = p._start_screen
    screen.api_tab_requested.emit()
    while screen._api_data.is_empty() and Time.get_ticks_msec()<end:
        await get_tree().create_timer(.05).timeout
    if screen._api_data.is_empty() or not screen._api_dns_on.disabled or screen._api_dns_url.editable or screen._api_dns_error.text!=screen._t("api_dns_unavailable"):
        get_tree().quit(2); return
    screen._api_dns_url.focus_exited.emit()
    await get_tree().create_timer(.2).timeout
    get_tree().quit()
''')
    assert capabilities==[False] and not dns_writes
