"""Measure the real packaged server launch from the editor without touching user projects."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
from urllib.request import Request, urlopen

import pytest

from .test_ui_bugs_live import ROOT, _find_godot, import_native_project, isolated_native_project


def _process_image(pid):
    """Return an image path only for the currently live PID."""
    if os.name != 'nt':
        return None
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.QueryFullProcessImageNameW.argtypes = (
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32))
    kernel.QueryFullProcessImageNameW.restype = ctypes.c_int
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    handle = kernel.OpenProcess(0x1000, 0, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        size = ctypes.c_uint32(32768)
        image = ctypes.create_unicode_buffer(size.value)
        if not kernel.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(size)):
            return None
        return Path(image.value)
    finally:
        kernel.CloseHandle(handle)


def _cleanup_owned_server(pid_files, expected_exe):
    """Stop only a server whose PID came from this isolated fixture and image matches."""
    for pid_file in pid_files:
        if not pid_file.is_file():
            continue
        try:
            pid = int(pid_file.read_text('utf-8').strip())
        except (OSError, ValueError):
            continue
        token_file = pid_file.parent / 'godot_agent_token.txt'
        if token_file.is_file():
            try:
                token = token_file.read_text('utf-8').strip()
                request = Request('http://127.0.0.1:5000/server/shutdown', data=b'{}',
                    headers={'X-Agent-Token': token, 'Content-Type': 'application/json'})
                with urlopen(request, timeout=3):
                    pass
            except Exception:
                pass
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and _process_image(pid) is not None:
            time.sleep(.1)
        image = _process_image(pid)
        if image is not None and image.resolve() == expected_exe.resolve():
            subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'],
                capture_output=True, check=False, timeout=10)


@pytest.mark.needs_live
def test_server_autostart_keeps_editor_responsive(isolated_native_project, tmp_path):
    if os.name != 'nt':
        pytest.skip('The packaged server launch measurement uses the Windows candidate')
    godot = _find_godot()
    if not godot:
        pytest.skip('Godot editor required')
    with socket.socket() as probe:
        try:
            probe.bind(('127.0.0.1', 5000))
        except OSError:
            pytest.skip('Port 5000 is occupied; no other service will be stopped')

    project, env, _ = isolated_native_project
    addon = project / 'addons/godot_agent'
    executable = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE') or
                      ROOT / 'python/dist/godot_agent_server.exe')
    installed = addon / 'python/dist/godot_agent_server.exe'
    installed.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(executable, installed)
    assert hashlib.sha256(installed.read_bytes()).digest() == hashlib.sha256(executable.read_bytes()).digest()

    # Keep this probe focused on chat-server startup, not API export or the
    # independent updater (both have their own editor-boundary regressions).
    panel = addon / 'editor/native/agent_panel.gd'
    panel_source = panel.read_text('utf-8')
    for method in ('_check_api_cache_freshness', '_check_updates_startup'):
        deferred_check = '\tcall_deferred("'+method+'")\n'
        assert panel_source.count(deferred_check) == 1
        panel_source = panel_source.replace(deferred_check, '\t# Disabled only in the disposable launch probe.\n')
    panel.write_text(panel_source, 'utf-8')

    launch = addon / 'editor/native/agent_server_launch.gd'
    launch_source = launch.read_text('utf-8')
    spawn = '\t\tvar pid := OS.create_process(executable, args, true)\n'
    assert launch_source.count(spawn) == 1
    launch.write_text(launch_source.replace(spawn,
        '\t\tvar create_started := Time.get_ticks_usec()\n' + spawn +
        '\t\tprint("SERVER_CREATE_MS ", (Time.get_ticks_usec()-create_started)/1000.0)\n'), 'utf-8')

    probe_dir = project / 'addons/server_launch_probe'
    probe_dir.mkdir()
    (probe_dir / 'plugin.cfg').write_text('[plugin]\nname="Server launch probe"\nscript="check.gd"\n', 'utf-8')
    (probe_dir / 'check.gd').write_text('''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func run():
    for i in 30: await get_tree().process_frame
    var panel = Engine.get_meta("_godot_agent_entry_owner")._dock
    var link = panel._link
    var started := Time.get_ticks_usec()
    link._maybe_autostart_server()
    var launch_ms := (Time.get_ticks_usec()-started)/1000.0
    var worst_frame_ms := launch_ms
    var until := Time.get_ticks_msec()+60000
    while link._server_wait_left > 0 and Time.get_ticks_msec() < until:
        var frame := Time.get_ticks_usec()
        await get_tree().process_frame
        worst_frame_ms = maxf(worst_frame_ms, (Time.get_ticks_usec()-frame)/1000.0)
    var pid_path := ProjectSettings.globalize_path("user://godot_agent_server.pid")
    var pid := 0
    if FileAccess.file_exists("user://godot_agent_server.pid"):
        var f := FileAccess.open("user://godot_agent_server.pid", FileAccess.READ)
        if f:
            pid = int(f.get_as_text().strip_edges())
            f.close()
    var result := {"launch_call_ms":launch_ms, "worst_frame_ms":worst_frame_ms,
        "ready_ms":(Time.get_ticks_msec()-int(started/1000))/1.0,
        "ready":link._server_wait_left == 0, "pid":pid, "pid_path":pid_path}
    print("SERVER_START_RESULT "+JSON.stringify(result))
    get_tree().quit(0 if result.ready else 2)
''', 'utf-8')

    settings = project / 'project.godot'
    enabled = settings.read_text('utf-8')
    settings.write_text(enabled.replace('"res://addons/godot_agent/plugin.cfg",',
        '"res://addons/godot_agent/plugin.cfg","res://addons/server_launch_probe/plugin.cfg",'), 'utf-8')
    import_native_project(project, env, godot)
    pid_root = Path(env['APPDATA'])
    log_path = project.parent / 'server-launch-probe.log'
    timed_out = False
    stopped_after_result = False
    with log_path.open('w+b') as output:
        process = subprocess.Popen([godot, '--headless', '--path', str(project), '--editor'],
            env=env, stdout=output, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 80
        while process.poll() is None and time.monotonic() < deadline:
            output.flush()
            if 'SERVER_START_RESULT ' in log_path.read_text('utf-8', errors='replace'):
                # In headless editor mode SceneTree.quit may leave the editor shell
                # alive. Stop only the exact disposable Godot process we started.
                stopped_after_result = True
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                break
            time.sleep(.1)
        if process.poll() is None:
            timed_out = True
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    try:
        _cleanup_owned_server(list(pid_root.rglob('godot_agent_server.pid')), installed)
    finally:
        log = log_path.read_text('utf-8', errors='replace')
    assert not timed_out, 'Server launch probe timed out:\n' + log
    assert (stopped_after_result or process.returncode == 0) and 'SCRIPT ERROR' not in log, log
    result, = [json.loads(line.removeprefix('SERVER_START_RESULT '))
        for line in log.splitlines() if line.startswith('SERVER_START_RESULT ')]
    print(json.dumps(result, sort_keys=True))
    print('\n'.join(line for line in log.splitlines() if line.startswith(('SERVER_CREATE_MS ', '[agent]'))))
    assert result['ready'] and result['pid'] > 0, log
    assert result['launch_call_ms'] < 1500, 'Synchronous path lookup/process creation stalled the editor'
    assert result['worst_frame_ms'] < 1500, 'Server startup stalled an editor frame'
