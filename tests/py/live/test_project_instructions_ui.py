"""Real editor dialogs and the installed, project-bound instructions helper."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from python.formats.mcp_instructions import proposal
from .test_ui_bugs_live import ROOT, _find_godot, import_native_project, isolated_native_project


PROBE = '''@tool
extends EditorPlugin

func _enter_tree(): call_deferred("run")

func wait_result(ui):
    while not ui._operation.is_empty():
        await get_tree().process_frame
    await get_tree().process_frame
    var dialog = ui._dialog
    if is_instance_valid(dialog) and not dialog is ConfirmationDialog:
        print("NOTICE:", dialog.dialog_text)
    return dialog

func snapshot(label):
    var path := "res://AGENTS.md"
    print(label, ":", FileAccess.get_sha256(path) if FileAccess.file_exists(path) else "absent")
    if OS.get_name() != "Windows" and FileAccess.file_exists(path):
        print("MODE_", label, ":", FileAccess.get_unix_permissions(path))

func run():
    for i in 10: await get_tree().process_frame
    var owner_plugin = Engine.get_meta("_godot_agent_entry_owner")
    if not ProjectSettings.globalize_path("user://").replace("\\\\", "/").begins_with(OS.get_environment("BUGREG_PROFILE_ROOT") + "/"):
        get_tree().quit(7)
        return
    print("HEADLESS_IDLE:", owner_plugin._instructions == null)
    owner_plugin._show_instructions(true)
    var ui = owner_plugin._instructions
    var dialog = await wait_result(ui)
    if not dialog is ConfirmationDialog:
        get_tree().quit(8)
        return
    var column = dialog.find_children("*", "VBoxContainer", true, false).filter(func(c): return c.get_child_count() == 2 and c.get_child(1) is TextEdit)[0]
    print("PREVIEW:", dialog.visible, ":", "Godot Agent MCP first" in column.get_child(1).text,
          ":", "CLAUDE.md" in column.get_child(0).text, ":", column.get_child(1).editable)
    snapshot("BEFORE")
    dialog.get_cancel_button().pressed.emit()
    await wait_result(ui)
    snapshot("DECLINED")
    owner_plugin._show_instructions(true)
    dialog = await wait_result(ui)
    print("SUPPRESSED:", not is_instance_valid(dialog))
    owner_plugin.dispatch_menu_id_for_test(303)
    dialog = await wait_result(ui)
    if not dialog is ConfirmationDialog:
        get_tree().quit(9)
        return
    dialog.get_ok_button().pressed.emit()
    dialog = await wait_result(ui)
    snapshot("APPLIED")
    dialog.hide()
    owner_plugin.dispatch_menu_id_for_test(303)
    dialog = await wait_result(ui)
    if not dialog is ConfirmationDialog or dialog.ok_button_text not in ["Undo", "Откатить"]:
        get_tree().quit(10)
        return
    dialog.get_ok_button().pressed.emit()
    await wait_result(ui)
    snapshot("RESTORED")
    print("CHAT_IDLE:", not FileAccess.file_exists("user://godot_agent_server.pid"))
    owner_plugin._dock._updater.cancel_update()
    get_tree().quit()
'''


@pytest.mark.needs_live
@pytest.mark.parametrize('before', (None, b'\xef\xbb\xbf# Keep this\r\nLocal rules'), ids=('create', 'append'))
def test_offer_decline_retry_and_undo(isolated_native_project, before):
    project, env, _ = isolated_native_project
    godot = _find_godot()
    if not godot:
        pytest.skip('Godot editor required')
    binary = 'godot_agent_server.exe' if os.name == 'nt' else 'godot_agent_server'
    installed = project / 'addons/godot_agent/python/dist' / binary
    installed.parent.mkdir(parents=True)
    shutil.copy2(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE') or ROOT / 'python/dist' / binary, installed)
    probe = project / 'addons/entry_probe'
    probe.mkdir()
    (probe / 'plugin.cfg').write_text('[plugin]\nname="MCP instructions probe"\nscript="check.gd"\n', 'utf-8')
    (probe / 'check.gd').write_text(PROBE, 'utf-8')
    path = project / 'AGENTS.md'
    if before is not None:
        path.write_bytes(before)
        if os.name == 'posix':
            path.chmod(0o640)
    (project / 'CLAUDE.md').write_bytes(b'private')
    import_native_project(project, env, godot)
    result = subprocess.run([godot, '--headless', '--path', str(project), '--editor'], env=env,
                            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    log = result.stdout + result.stderr
    assert result.returncode == 0 and 'SCRIPT ERROR' not in log, log
    original = 'absent' if before is None else hashlib.sha256(before).hexdigest()
    final = hashlib.sha256((before or b'') + proposal(before)[1].encode()).hexdigest()
    for expected in ('HEADLESS_IDLE:true', 'PREVIEW:true:true:' + str(before is None).lower() + ':false',
                     'BEFORE:' + original, 'DECLINED:' + original, 'SUPPRESSED:true',
                     'APPLIED:' + final, 'RESTORED:' + original, 'CHAT_IDLE:true'):
        assert expected in log, log
    assert (path.read_bytes() if path.exists() else None) == before
    if os.name == 'posix' and before is not None:
        for phase in ('BEFORE', 'DECLINED', 'APPLIED', 'RESTORED'):
            assert f'MODE_{phase}:{0o640}' in log.splitlines(), log
        assert path.stat().st_mode & 0o7777 == 0o640
    assert (project / 'CLAUDE.md').read_bytes() == b'private'
    assert not list(project.parent.rglob('godot_agent_instructions_*.json'))
