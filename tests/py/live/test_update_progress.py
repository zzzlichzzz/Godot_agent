"""The real Godot updater never claims download before launch or during closure."""
import os
from pathlib import Path
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

import pytest


ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def updater_probe(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN') or os.environ.get('GODOT_BIN')
    assert godot and Path(godot).is_file(), 'A real Godot editor is required'
    project = tmp_path / 'project'
    native = project / 'addons/godot_agent/editor/native'
    native.mkdir(parents=True)
    for name in ('agent_updater.gd', 'agent_update_launch.gd', 'agent_release_notes.gd',
                 'agent_theme.gd', 'agent_panel_part4.gd', 'agent_server.gd', 'agent_locale.gd'):
        shutil.copy2(ROOT / 'editor/native' / name, native / name)
    (native.parents[1] / 'plugin.cfg').write_text('[plugin]\nversion="0.10.3"\nscript="editor/native/agent_entry.gd"\n', 'utf-8')
    (project / 'project.godot').write_text('config_version=5\n[application]\nconfig/name="Update phases"\n', 'utf-8')
    def run(script):
        (project / 'probe.gd').write_text(script, 'utf-8')
        env = dict(os.environ, APPDATA=str(tmp_path / 'userdata'), XDG_DATA_HOME=str(tmp_path / 'userdata'))
        for args in (['--headless', '--editor', '--import'], ['--headless', '--script', 'res://probe.gd']):
            try:
                result = subprocess.run([godot, '--path', str(project), *args], env=env,
                                        capture_output=True, timeout=45)
            except subprocess.TimeoutExpired as error:
                raise AssertionError(((error.stdout or b'') + (error.stderr or b'')).decode('utf-8', 'replace')) from None
            text = (result.stdout + result.stderr).decode('utf-8', 'replace')
            assert result.returncode == 0 and 'SCRIPT ERROR' not in text, text
        assert 'UPDATE_PHASES_OK' in text, text
    return project, run


def test_helper_launch_and_wait_phases_replace_stale_download_text(updater_probe):
    project, run_probe = updater_probe
    # Exercise terminal helper failure, not the earlier missing-file guard.
    # Windows rejects these bytes at launch; POSIX may start a child that then exits.
    dist = project / 'addons/godot_agent/python/dist'
    dist.mkdir(parents=True)
    filename = 'godot_agent_server.exe' if os.name == 'nt' else 'godot_agent_server'
    (dist / filename).write_bytes(b'not an executable')
    run_probe('''extends SceneTree
class ProbePanel:
    extends Node
    var _update_dialog_progress = ProgressBar.new()
    var _update_dialog_status = Label.new()
    var _update_dialog_btn_auto = Button.new()
    func _init():
        add_child(_update_dialog_progress)
        add_child(_update_dialog_status)
        add_child(_update_dialog_btn_auto)
    func _t(key: String) -> String:
        return load("res://addons/godot_agent/editor/native/agent_locale.gd").EN.get(key, key)
var events: Array = []
var failures: Array = []
func need(value: bool, message: String):
    if not value:
        push_error("UPDATE_PHASES: " + message)
        quit(1)
        assert(false)
func _initialize(): call_deferred("run")
func run():
    var updater = load("res://addons/godot_agent/editor/native/agent_updater.gd").new()
    root.add_child(updater)
    updater.update_progress.connect(func(phase, current, total): events.append([phase, current, total]))
    updater.update_error.connect(func(message): failures.append(message))
    updater.start_update()
    need(events == [["preparing_helper", 0, 0]] and updater._pid <= 0, "claimed download before helper launch")
    var deadline = Time.get_ticks_msec() + 5000
    while (is_instance_valid(updater._launcher) or updater._pid > 0) and Time.get_ticks_msec() < deadline:
        await process_frame
    need(not is_instance_valid(updater._launcher) and failures.size() == 1 and updater._pid <= 0, "invalid helper must reach one terminal failure")
    var panel = ProbePanel.new()
    root.add_child(panel)
    var part4 = load("res://addons/godot_agent/editor/native/agent_panel_part4.gd")
    part4._on_updater_progress(panel, "downloading", 262144, 524288)
    need("50%" in panel._update_dialog_status.text, "progress must use byte ratio, not byte count as percent")
    need(panel._update_dialog_progress.value == 262144, "measured byte progress missing")
    part4._on_updater_progress(panel, "downloading", 262144, 0)
    need(not "%" in panel._update_dialog_status.text, "unknown length fabricated percentage")
    for phase in ["preparing_helper", "checking_release", "connecting", "verifying", "awaiting_confirmation", "stopping_server", "waiting_for_editor", "waiting_for_runtime", "installing", "rolling_back", "completed", "failed"]:
        panel._update_dialog_status.text = "OLD_DOWNLOAD_STATUS"
        part4._on_updater_progress(panel, phase, 0, 0)
        need(not "OLD_DOWNLOAD_STATUS" in panel._update_dialog_status.text, "ignored phase " + phase)
        need(not "successfully installed" in panel._update_dialog_status.text, "completion before result receipt")
    DirAccess.make_dir_recursive_absolute(updater._job)
    var path: String = updater._job.path_join("progress.json")
    var file := FileAccess.open(path, FileAccess.WRITE)
    file.store_string(JSON.stringify({"schema":1, "operation":"prepare", "phase":"downloading", "current":123, "total":456}))
    file.close()
    updater._read_progress()
    need(events[-1] == ["downloading",123,456], "helper progress was not polled")
    var count := events.size()
    updater._read_progress()
    need(events.size() == count, "duplicate progress flooded editor")
    file = FileAccess.open(path, FileAccess.WRITE)
    file.store_string(JSON.stringify({"operation":"apply", "phase":"completed"}))
    file.close()
    updater._read_progress()
    need(events.size() == count, "foreign operation progress trusted")
    updater.queue_free()
    panel.queue_free()
    await process_frame
    print("UPDATE_PHASES_OK")
    quit()
''')


def test_shutdown_ack_required_before_approved_apply_launch(updater_probe):
    project, run_probe = updater_probe
    observed = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            observed.append((self.path, self.headers.get('X-Agent-Token'),
                             json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
            time.sleep(0.15)  # The editor must continue processing frames during shutdown.
            body = b'{"ok":true}' if self.path == '/ok' else b'not-json' if self.path == '/bad' else b'{"ok":false}'
            self.send_response(403 if self.path == '/forbidden' else 503 if self.path == '/unavailable' else 200)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    (project / 'capture.gd').write_text('''extends "res://addons/godot_agent/editor/native/agent_updater.gd"
var launches: Array = []
func _launch(operation: String, fresh: bool):
    launches.append([operation, fresh])
''', 'utf-8')
    try:
        run_probe('''extends SceneTree
var errors: Array = []
var ticks := 0
func _initialize():
    process_frame.connect(func(): ticks += 1)
    call_deferred("run")
func run():
    var updater = load("res://capture.gd").new()
    root.add_child(updater)
    updater.update_error.connect(func(message): errors.append(message))
    var file := FileAccess.open("user://godot_agent_token.txt", FileAccess.WRITE)
    file.store_string("updater-test-only")
    file.close()
    for endpoint in ["forbidden", "unavailable", "bad", "ok"]:
        updater.server_shutdown_url = "http://127.0.0.1:PORT/" + endpoint
        updater._confirmation = ConfirmationDialog.new()
        updater.add_child(updater._confirmation)
        var before := ticks
        await updater._schedule_install()
        if ticks <= before or updater._scheduling:
            push_error("Shutdown blocked editor frames")
            quit(1)
            return
        if endpoint != "ok" and not updater.launches.is_empty():
            push_error("Apply launched without shutdown acknowledgement")
            quit(2)
            return
    if errors.size() != 3 or updater.launches != [["apply", false]]:
        push_error("Wrong shutdown/launch results")
        quit(3)
        return
    updater.queue_free()
    await process_frame
    print("UPDATE_PHASES_OK")
    quit()
'''.replace('PORT', str(server.server_port)))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    assert [row[0] for row in observed] == ['/forbidden', '/unavailable', '/bad', '/ok']
    for _, token, body in observed:
        assert token == 'updater-test-only'
        assert Path(body['project_root']) == project
        assert body['user_data_dir'] and not Path(body['user_data_dir']).is_relative_to(project)
