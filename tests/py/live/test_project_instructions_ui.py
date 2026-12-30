"""Real editor dialogs and the installed, project-bound instructions helper."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from python.formats.mcp_instructions import BLOCK, BLOCKS, PRIORITY, proposal
from .test_mcp_feedback import call, mcp, ok, physical
from .test_ui_bugs_live import ROOT, _find_godot, import_native_project, isolated_native_project


@pytest.mark.needs_live
@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_project_instructions_match_stdio_and_csharp_overloads(mcp):
    client, project = mcp
    methods = ['    int Add(int n) => n + 1;', '    float Add(float n) => n + 1;']
    (project / 'Counter.cs').write_bytes(('class Counter {\n' + '\n'.join(methods) + '\n}\n').encode())
    (project / 'AGENTS.md').write_bytes(b'# Private project rules\n' + BLOCKS[0].encode())
    before = physical(project)
    instructions = client.rpc('initialize', protocolVersion='2025-11-25', capabilities={})['instructions']
    assert instructions.startswith(PRIORITY + '\n\n')
    assert 'Private project rules' not in instructions and 'inspect GDScript functions.' not in instructions
    assert PRIORITY in proposal((project / 'AGENTS.md').read_bytes()).addition
    args = dict(path='res://Counter.cs', names=['Add'])
    result = ok(client, 'functions', **args, format='full')
    assert [f['snippet'] for f in result['functions']] == methods
    code = client.rpc('tools/call', name='functions', arguments=args)
    assert not code['isError'] and code['content'][0]['text'] == '\n\n'.join(methods)
    symbol = dict(kind='function', old_name='Add')
    assert call(client, 'usages', declaration_path=args['path'], **symbol)['kind'] == 'invalid_input'
    for method, location in zip(methods, (':2:9', ':3:11')):
        key = args['path'] + location
        selected = ok(client, 'usages', declaration=key, function_context=True, **symbol)
        assert selected['declaration'] == key and selected['function_context']['body'] == method
    assert physical(project) == before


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
    var previous = OS.get_environment("MCP_UPDATE_PROBE")
    if previous != "0":
        var key = ProjectSettings.globalize_path("res://").trim_suffix("/").sha256_text()
        var folder = "user://rebuild_state/cli/instructions/" + key
        DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(folder))
        var seen = FileAccess.open(folder + "/seen", FileAccess.WRITE)
        seen.store_line(previous)
        seen.close()
    owner_plugin._show_instructions(true)
    var ui = owner_plugin._instructions
    var dialog = await wait_result(ui)
    if not dialog is ConfirmationDialog:
        get_tree().quit(8)
        return
    print("DIALOG_GEOMETRY:", dialog.size, ":", dialog.min_size, ":", get_tree().root.size)
    var views = dialog.find_children("*", "TextEdit", true, false)
    var column = dialog.find_children("*", "VBoxContainer", true, false).filter(func(c): return c.get_child_count() == 2 and c.get_child(0) is Label)[0]
    print("PREVIEW:", dialog.visible, ":", "Godot Agent MCP first" in views[0].text,
          ":", "CLAUDE.md" in column.get_child(0).text, ":", views[0].editable)
    print("GUIDE:", "C# methods" in views[0].text, ":", "Local rules" in views[0].text)
    print("NEW_GUIDE:", "graph=true" in views[0].text, ":", "`scenario`" in views[0].text)
    if views.size() == 2:
        var old_phrase = "inspect GDScript functions." if previous == "1" else "C# methods"
        print("UPDATE:", dialog.ok_button_text in ["Update", "Обновить"], ":", old_phrase in views[1].text,
              ":", "Local rules" in views[1].text, ":", views[1].editable)
        print("OLD_GRAPH:", "graph=true" in views[1].text)
    snapshot("BEFORE")
    dialog.get_cancel_button().pressed.emit()
    await wait_result(ui)
    snapshot("DECLINED")
    var previous_request = ui._request
    owner_plugin._show_instructions(true)
    dialog = await wait_result(ui)
    print("SUPPRESSED:", not is_instance_valid(dialog) and ui._request == previous_request)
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
@pytest.mark.parametrize('before', (None, b'\xef\xbb\xbf# Keep this\r\nLocal rules',
    b'\xef\xbb\xbf# Local rules\r\n' + BLOCKS[0].replace('\n', '\r\n').encode() + b'# More\n',
    b'\xef\xbb\xbf# Local rules\r\n' + BLOCKS[1].replace('\n', '\r\n').encode() + b'# More\n'),
    ids=('create', 'append', 'update', 'update-second'))
def test_offer_decline_retry_and_undo(isolated_native_project, before):
    project, env, _ = isolated_native_project
    godot = _find_godot()
    if not godot:
        pytest.skip('Godot editor required')
    binary = 'godot_agent_server.exe' if os.name == 'nt' else 'godot_agent_server'
    installed = project / 'addons/godot_agent/python/dist' / binary
    installed.parent.mkdir(parents=True)
    shutil.copy2(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE') or ROOT / 'python/dist' / binary, installed)
    artifact = 'contract/mcp_instructions.md'
    template = project / 'addons/godot_agent' / artifact
    template.parent.mkdir(exist_ok=True)
    shutil.copy2(ROOT / artifact, template)
    update = before and b'godot-agent:mcp' in before
    env['MCP_UPDATE_PROBE'] = '1' if update else '0'
    if update and b'C# methods' in before:
        env['MCP_UPDATE_PROBE'] = hashlib.sha256(BLOCKS[1].encode()).hexdigest()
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
    try:
        result = subprocess.run([godot, '--headless', '--path', str(project), '--editor'], env=env,
                                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    except subprocess.TimeoutExpired as error:
        pytest.fail(f'Instructions probe timed out: {error.stdout!s}\n{error.stderr!s}')
    log = result.stdout + result.stderr
    assert result.returncode == 0 and 'SCRIPT ERROR' not in log, log
    original = 'absent' if before is None else hashlib.sha256(before).hexdigest()
    if update:
        assert 'UPDATE:true:true:false:false' in log, log
        assert 'OLD_GRAPH:false' in log, log
        after = b'\xef\xbb\xbf# Local rules\r\n' + BLOCK.replace('\n', '\r\n').encode() + b'# More\n'
    else:
        after = (before or b'') + proposal(before).addition.encode()
    final = hashlib.sha256(after).hexdigest()
    for expected in ('HEADLESS_IDLE:true', 'PREVIEW:true:true:' + str(before is None).lower() + ':false',
                     'GUIDE:true:false', 'NEW_GUIDE:true:true',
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


@pytest.mark.needs_live
def test_instructions_preview_dialog_geometry(isolated_native_project):
    project, env, _ = isolated_native_project
    godot = _find_godot()
    if not godot:
        pytest.skip('Godot editor required')
    import_native_project(project, env, godot)
    (project / 'preview.txt').write_text(proposal(None)[1], 'utf-8')
    probe = project / 'probe_instructions_dialog.gd'
    probe.write_text('''extends SceneTree
const Instructions = preload("res://addons/godot_agent/editor/native/agent_instructions.gd")

func _init() -> void:
    call_deferred("measure_dialog")

func measure_dialog() -> void:
    root.size = Vector2i(1280, 720)
    var owner = Instructions.new()
    root.add_child(owner)
    owner._confirm({"create": true, "claude": true,
        "addition": FileAccess.get_file_as_string("res://preview.txt")}, false)
    await process_frame
    var dialog = owner._dialog
    var preview = dialog.find_children("*", "TextEdit", true, false)[0]
    var column = dialog.find_children("*", "VBoxContainer", true, false)[0]
    var description = column.get_child(0)
    print("DIALOG_GEOMETRY:", dialog.size.x, ":", dialog.size.y, ":", root.size.x, ":", root.size.y)
    print("DIALOG_MINIMUM:", column.size, ":", column.get_combined_minimum_size(), ":", description.size, ":", description.get_combined_minimum_size())
    print("PREVIEW_GEOMETRY:", preview.size.x, ":", preview.size.y, ":", preview.get_v_scroll_bar().visible)
    print("PREVIEW_FIT:", preview.get("scroll_fit_content_height"), ":", preview.get_combined_minimum_size().y, ":", preview.text.length())
    print("DIALOG_BUTTONS:", dialog.get_ok_button().visible, ":", dialog.get_cancel_button().visible)
    quit()
''', 'utf-8')
    result = subprocess.run([godot, '--headless', '--path', str(project), '--script', str(probe)], env=env,
                            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90)
    log = result.stdout + result.stderr
    assert result.returncode == 0, log
    assert 'DIALOG_GEOMETRY:' in log and 'PREVIEW_GEOMETRY:' in log and 'DIALOG_BUTTONS:true:true' in log, log
    geometry = next(line for line in log.splitlines() if line.startswith('DIALOG_GEOMETRY:'))
    _, width, height, viewport_width, viewport_height = geometry.split(':')
    assert int(width) <= 700 and int(height) <= 400, log
    assert int(width) < int(viewport_width) and int(height) < int(viewport_height), log
    preview = next(line for line in log.splitlines() if line.startswith('PREVIEW_GEOMETRY:'))
    assert float(preview.split(':')[2]) <= 180, log
