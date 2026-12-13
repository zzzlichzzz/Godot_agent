"""Actual ClassDB export through the authenticated production dock/HTTP path."""
import json

import pytest
from flask import request

from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


PROBE = '''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 12000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.05).timeout
    return check.call()
func mode(value: String):
    var file := FileAccess.open("user://api-test-mode", FileAccess.WRITE)
    file.store_string(value); file.close()
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return FileAccess.file_exists("user://api-saved-1") and not p._is_network_busy and not p._link.is_inflight()):
        get_tree().quit(3); return
    # A valid file at the same engine version must not trigger another export.
    p._check_api_cache_freshness()
    if not await until(func(): return FileAccess.file_exists("user://api-status-2") and not p._is_network_busy):
        get_tree().quit(4); return
    await get_tree().create_timer(0.15).timeout
    if FileAccess.file_exists("user://api-saved-2"): get_tree().quit(5); return
    mode("old")
    p._check_api_cache_freshness()
    if not await until(func(): return FileAccess.file_exists("user://api-saved-2") and not p._is_network_busy):
        get_tree().quit(6); return
    mode("fail")
    p._check_api_cache_freshness()
    if not await until(func(): return FileAccess.file_exists("user://api-failed") and not p._is_network_busy):
        get_tree().quit(7); return
    if FileAccess.file_exists("user://api-saved-3"): get_tree().quit(8); return
    # Failed export is still missing, so a later successful check must retry.
    mode("missing")
    p._check_api_cache_freshness()
    if not await until(func(): return FileAccess.file_exists("user://api-saved-3") and not p._is_network_busy):
        get_tree().quit(9); return
    get_tree().quit()
'''


@pytest.mark.needs_live
def test_full_api_cache_missing_same_changed_and_failed(dock_http, monkeypatch):
    from python.kernel.errors import AppError
    from python.runtime.panel_services import PanelServices
    app, _, state, _, run = dock_http
    original = PanelServices.cache
    saved, statuses, exchanges, exports = [], [], [], []

    def cache(self, classes=None, version=''):
        mode_path = state / 'api-test-mode'
        mode = mode_path.read_text('utf-8') if mode_path.exists() else 'missing'
        if classes is not None:
            if mode == 'fail':
                (state / 'api-failed').touch()
                raise AppError('unavailable', 'Synthetic cache staging failure')
            result = original(self, classes, version)
            exports.append(classes['Object'])
            saved.append((len(classes), len(json.dumps(classes).encode()), version))
            mode_path.write_text('stored', 'utf-8')
            (state / f'api-saved-{len(saved)}').touch()
            return result
        actual = original(self)
        if mode in ('missing', 'fail'):
            actual = dict(has_cache=False, cached_version='')
        elif mode == 'old':
            actual = dict(has_cache=True, cached_version='synthetic-old-engine')
        statuses.append(actual)
        (state / f'api-status-{len(statuses)}').touch()
        return actual

    monkeypatch.setattr(PanelServices, 'cache', cache)

    @app.after_request
    def observe(response):
        if request.path in ('/project/api_cache_status', '/project/update_api_cache'):
            exchanges.append((request.path, request.content_length, response.status_code))
        return response

    run(PROBE)
    assert len(saved) == 3 and len(statuses) == 5
    for obj in exports:
        assert '...' in obj['signatures']['call_deferred']
        minimum, maximum = obj['methods']['call_deferred']
        assert minimum == 1 and maximum > 2  # legacy readers still compare argc <= maximum
        assert obj['methods']['get_class'] == [0, 0]
    assert all(count > 500 and size > 1_000_000 and version for count, size, version in saved)
    updates = [(size, code) for path, size, code in exchanges if path.endswith('update_api_cache')]
    assert [code for _, code in updates] == [200, 200, 503, 200]
    assert all(size < 1_000_000 for size, _ in updates)
    assert all(code == 200 for path, _, code in exchanges if path.endswith('api_cache_status'))
    assert app.config['MAX_CONTENT_LENGTH'] == 1_000_000
