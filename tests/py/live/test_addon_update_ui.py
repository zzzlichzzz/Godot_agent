"""deployment.updates: real Godot version/root and safe legacy entrypoint."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from .test_qwen_dock_turn import PROBE, dock_http
from .test_ui_bugs_live import isolated_native_project

ROOT = Path(__file__).resolve().parents[3]


def test_updater_reads_actual_renamed_addon_version_and_refuses_raw_zip(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN') or os.environ.get('GODOT_BIN')
    assert godot and Path(godot).is_file(), 'A real Godot editor is required'
    project = tmp_path / 'project'
    addon = project / 'addons' / 'Agent с пробелом'
    native = addon / 'editor' / 'native'
    native.mkdir(parents=True)
    # Keep the real updater's local preload dependencies in the renamed addon.
    # Missing dependencies are fixture failures, not a reason to alter production.
    for name in ('agent_updater.gd', 'agent_release_notes.gd', 'agent_theme.gd'):
        shutil.copy2(ROOT / 'editor/native' / name, native / name)
    (addon / 'plugin.cfg').write_text('[plugin]\nversion="0.8.0"\nscript="editor/native/agent_entry.gd"\n', encoding='utf-8')
    (project / 'project.godot').write_text('[application]\nconfig/name="Updater test"\n', encoding='utf-8')
    (project / 'probe.gd').write_text('''extends SceneTree
func _initialize():
    var updater = load("res://addons/Agent с пробелом/editor/native/agent_updater.gd").new()
    if updater.get_current_version() != "0.8.0":
        printerr("Wrong addon version/root: " + updater.get_current_version())
        quit(3)
        return
    if updater.verify_and_install_zip("res://not-a-release.zip").get("ok", true):
        quit(4)
        return
    updater.free()
    print("UPDATE_UI_OK")
    quit(0)
''', encoding='utf-8')
    env = dict(os.environ, APPDATA=str(tmp_path / 'userdata'), XDG_DATA_HOME=str(tmp_path / 'userdata'))
    try:
        result = subprocess.run([godot, '--headless', '--path', str(project), '--script', 'res://probe.gd',
                                 '--quit-after', '100'],
                                env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40)
    except subprocess.TimeoutExpired as error:
        output = ''.join(part.decode('utf-8', 'replace') if isinstance(part, bytes) else (part or '')
                         for part in (error.stdout, error.stderr))
        raise AssertionError(output) from None
    output = result.stdout + result.stderr
    assert result.returncode == 0 and 'UPDATE_UI_OK' in output and 'SCRIPT ERROR' not in output, output


def test_real_menu_badge_opens_release_details_without_applying(dock_http, monkeypatch):
    _, project, _, _, run_probe = dock_http
    before = (project / 'addons/godot_agent/plugin.cfg').read_bytes()
    script = PROBE.split('    p._request_chats("new"')[0] + '''
    get_tree().create_timer(5.0).timeout.connect(func(): get_tree().quit(99))
    p._updater.cancel_update()
    p._updater._publish({"version":"0.9.0", "has_update":true, "body":"Test release"})
    if not p._update_badge.visible or not "0.9.0" in p._update_badge.text:
        get_tree().quit(20);return
    p._update_badge.pressed.emit()
    if not p._update_dialog.visible or not "0.9.0" in p._update_dialog_version_label.text:
        printerr("UPDATE_DIALOG_PROBE ", p._update_dialog.visible, " ", p._update_dialog_version_label.text)
        get_tree().quit(21);return
    if not p._update_dialog_btn_auto.pressed.is_connected(p._on_update_auto_pressed):
        get_tree().quit(22);return
    get_tree().quit()
'''
    observed = []
    execute = subprocess.run
    def capture(*args, **kwargs):
        result = execute(*args, **kwargs)
        if '--editor' in args[0]:
            observed.append((result.stdout + result.stderr).decode('utf-8', 'replace'))
        return result
    monkeypatch.setattr(subprocess, 'run', capture)
    try:
        run_probe(script)
    except (AssertionError, subprocess.TimeoutExpired) as error:
        if isinstance(error, subprocess.TimeoutExpired):
            output = (error.output or b'') + (error.stderr or b'')
            output = output.decode('utf-8', 'replace')
            diagnostic = '\n'.join(line for line in output.splitlines()
                if any(marker in line for marker in ('SCRIPT ERROR', 'ERROR:', 'UPDATE_DIALOG_PROBE', ' at:')))
        else:
            diagnostic = '\n'.join(line for line in (observed[-1] if observed else str(error)).splitlines()
                if any(marker in line for marker in ('SCRIPT ERROR', 'ERROR:', 'UPDATE_DIALOG_PROBE', ' at:')))
        raise AssertionError(diagnostic or 'Godot update menu probe timed out') from None
    assert (project / 'addons/godot_agent/plugin.cfg').read_bytes() == before


@pytest.mark.parametrize('entrypoint', ('check_for_updates()', 'check_for_updates(true)', 'start_update()'))
def test_missing_bundled_updater_refuses_without_engine_error_or_helper_state(tmp_path, entrypoint):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN') or os.environ.get('GODOT_BIN')
    assert godot and Path(godot).is_file(), 'A real Godot executable is required'
    project = tmp_path / 'project'
    addon = project / 'addons/godot_agent'
    native = addon / 'editor/native'
    native.mkdir(parents=True)
    for name in ('agent_updater.gd', 'agent_release_notes.gd', 'agent_theme.gd'):
        shutil.copy2(ROOT / 'editor/native' / name, native / name)
    (addon / 'plugin.cfg').write_text('[plugin]\nversion="0.10.1"\n', encoding='utf-8')
    (project / 'project.godot').write_text(
        '[application]\nconfig/name="Missing bundled updater regression"\n', encoding='utf-8')
    assert not (addon / 'python/dist').exists(), 'Fixture must not install a helper'
    userdata = tmp_path / 'userdata'
    userdata.mkdir()
    temporary = tmp_path / 'temporary'
    temporary.mkdir()
    (project / 'probe.gd').write_text('''extends SceneTree
func _initialize():
    var updater = load("res://addons/godot_agent/editor/native/agent_updater.gd").new()
    var errors: Array[String] = []
    var progress: Array = []
    updater.update_error.connect(func(message: String): errors.append(message))
    updater.update_progress.connect(func(phase: String, current: int, total: int): progress.append([phase, current, total]))
    updater.ENTRYPOINT
    var filename := "godot_agent_server.exe" if OS.get_name() == "Windows" else "godot_agent_server"
    var report := {
        "errors": errors, "progress": progress, "pid": updater._pid,
        "job": updater._job, "helper": updater._helper, "phase": updater._phase,
        "source_exists": FileAccess.file_exists(updater.get_addon_root().path_join("python/dist/" + filename)),
        "external_state_exists": DirAccess.dir_exists_absolute(ProjectSettings.globalize_path("user://agent-updates")),
        "cache_exists": FileAccess.file_exists(updater.CACHE_FILE),
        "user_dir": ProjectSettings.globalize_path("user://")
    }
    var result_file := FileAccess.open("res://probe_result.json", FileAccess.WRITE)
    result_file.store_string(JSON.stringify(report))
    result_file.close()
    print("MISSING_UPDATER_RESULT")
    updater.free()
    quit(0)
'''.replace('ENTRYPOINT', entrypoint), encoding='utf-8')
    env = dict(os.environ, APPDATA=str(userdata), XDG_DATA_HOME=str(userdata),
               XDG_CONFIG_HOME=str(userdata), TMP=str(temporary), TEMP=str(temporary))
    try:
        result = subprocess.run(
            [godot, '--headless', '--path', str(project), '--script', 'res://probe.gd', '--quit-after', '100'],
            env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40)
    except subprocess.TimeoutExpired as error:
        output = ''.join(part.decode('utf-8', 'replace') if isinstance(part, bytes) else (part or '')
                         for part in (error.stdout, error.stderr))
        (tmp_path / 'godot.log').write_text(output, encoding='utf-8')
        raise AssertionError(output) from None
    output = result.stdout + result.stderr
    (tmp_path / 'godot.log').write_text(output, encoding='utf-8')
    assert result.returncode == 0 and 'MISSING_UPDATER_RESULT' in output, output
    # FileAccess preserves the exact UTF-8 user-facing refusal on Windows,
    # independently of the console pipe's active codepage.
    report = json.loads((project / 'probe_result.json').read_text(encoding='utf-8'))
    (tmp_path / 'probe_result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    assert 'ERROR:' not in output and 'SCRIPT ERROR' not in output, output
    assert report['errors'] == ['Нет bundled updater для этой платформы. Установите полный platform release.'], report
    assert report['pid'] <= 0 and report['job'] == '' and report['helper'] == '' and report['phase'] == '', report
    assert report['progress'] == [] and not report['source_exists'], report
    assert not report['external_state_exists'] and not report['cache_exists'], report
    user_dir = Path(report['user_dir'])
    assert not (user_dir / 'agent-updates').exists()
    assert not (user_dir / 'godot_agent_update_check.json').exists()
