"""Measure real plugin enable and API export on a disposable editor project."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from .test_ui_bugs_live import ROOT, _find_godot, import_native_project, isolated_native_project


def _instrument_statement(source, statement, replacement):
    """Refuse drift; never match a substring inside a differently nested line."""
    anchor = '\n' + statement
    assert source.count(anchor) == 1, 'Startup instrumentation anchor changed: ' + repr(statement)
    return source.replace(anchor, '\n' + replacement, 1)


@pytest.mark.needs_live
def test_plugin_enable_and_api_export_responsiveness(isolated_native_project):
    godot = _find_godot()
    if not godot:
        pytest.skip('Godot editor required')
    project, env, _ = isolated_native_project
    addon = project / 'addons/godot_agent'
    # Exercise the trusted installed helper, not a downloaded or synthetic executable.
    binary = 'godot_agent_server.exe' if Path(godot).suffix == '.exe' else 'godot_agent_server'
    (addon / 'python/dist').mkdir(parents=True)
    shutil.copy2(ROOT / 'python/dist' / binary, addon / 'python/dist' / binary)
    entry = addon / 'editor/native/agent_entry.gd'
    source = entry.read_text('utf-8')
    for method in ('_load_locale', '_register_signals', '_build_menu', '_build_context_menus',
                   '_build_debugger', '_build_dock'):
        call = '\t' + method + '()\n'
        source = _instrument_statement(source, call,
            '\tvar start' + method + ' := Time.get_ticks_usec()\n' + call +
            '\tprint("STARTUP_STAGE ' + method + ' ", (Time.get_ticks_usec()-start' + method + ')/1000.0)\n')
    entry.write_text(source, 'utf-8')
    updater = addon / 'editor/native/agent_update_launch.gd'
    source = updater.read_text('utf-8')
    source = _instrument_statement(source, '\tif fresh:\n',
        '\tvar launch_start := Time.get_ticks_usec()\n\tif fresh:\n')
    call = '\tfor name in ["result.json", "progress.json"]:\n'
    source = _instrument_statement(source, call,
        '\tprint("STARTUP_STAGE helper_copy_ms ", (Time.get_ticks_usec()-launch_start)/1000.0)\n' + call)
    call = '\tvar pid := OS.create_process(helper, args, false)\n'
    source = _instrument_statement(source, call, '\tlaunch_start = Time.get_ticks_usec()\n' + call +
        '\tprint("STARTUP_STAGE helper_create_ms ", (Time.get_ticks_usec()-launch_start)/1000.0)\n')
    updater.write_text(source, 'utf-8')
    probe = project / 'addons/entry_probe'
    probe.mkdir()
    (probe / 'plugin.cfg').write_text('[plugin]\nname="Startup probe"\nscript="check.gd"\n', 'utf-8')
    (probe / 'check.gd').write_text('''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func run():
    for i in 30: await get_tree().process_frame
    var began := Time.get_ticks_usec()
    EditorInterface.set_plugin_enabled("godot_agent", true)
    var enabled_ms := (Time.get_ticks_usec()-began)/1000.0
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    var worst_frame_ms := 0.0
    var helper_started := false
    var frames := 0
    var deadline := Time.get_ticks_msec() + 45000
    while frames < 60 or (not helper_started and Time.get_ticks_msec() < deadline):
        var frame := Time.get_ticks_usec()
        await get_tree().process_frame
        worst_frame_ms = maxf(worst_frame_ms, (Time.get_ticks_usec()-frame)/1000.0)
        helper_started = helper_started or p._updater._pid > 0
        frames += 1
    var exporter = load("res://addons/godot_agent/editor/native/agent_api_export.gd")
    began = Time.get_ticks_usec()
    var classes: Dictionary = exporter.export_classes()
    var export_ms := (Time.get_ticks_usec()-began)/1000.0
    began = Time.get_ticks_usec()
    var encoded := Marshalls.raw_to_base64(JSON.stringify(classes).to_utf8_buffer().compress(FileAccess.COMPRESSION_GZIP))
    var encode_ms := (Time.get_ticks_usec()-began)/1000.0
    var result := {"enable_ms":enabled_ms, "worst_frame_ms":worst_frame_ms, "export_ms":export_ms,
        "encode_ms":encode_ms, "classes":classes.size(), "encoded_bytes":encoded.length(),
        "update_helper_started":helper_started,
        "server_pid_exists":FileAccess.file_exists("user://godot_agent_server.pid")}
    print("STARTUP_RESULT " + JSON.stringify(result))
    p._updater.cancel_update()
    get_tree().quit()
''', 'utf-8')
    (project / 'project.godot').write_text((project / 'project.godot').read_text('utf-8').replace(
        '"res://addons/godot_agent/plugin.cfg",', ''), 'utf-8')
    import_native_project(project, env, godot)
    try:
        run = subprocess.run([godot, '--headless', '--path', str(project), '--editor'],
            env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=65)
    except subprocess.TimeoutExpired as error:
        log = ((error.stdout or b'') + (error.stderr or b'')).decode('utf-8', errors='replace')
        (project.parent / 'startup-probe.log').write_text(log, 'utf-8')
        pytest.fail('Startup probe timed out:\n' + log)
    log = run.stdout + run.stderr
    (project.parent / 'startup-probe.log').write_text(log, 'utf-8')
    assert run.returncode == 0 and 'SCRIPT ERROR' not in log, log
    result, = [json.loads(line.removeprefix('STARTUP_RESULT '))
        for line in log.splitlines() if line.startswith('STARTUP_RESULT ')]
    print(json.dumps(result, sort_keys=True))
    print('\n'.join(line for line in log.splitlines() if line.startswith('STARTUP_STAGE')))
    assert result['classes'] > 1000 and result['encoded_bytes'] > 0
    assert not result['server_pid_exists'], 'Enabling the addon must not start its chat server'
    assert result['update_helper_started'], 'Background checking must still launch the trusted helper'
    assert result['enable_ms'] < 2000, 'Plugin construction stalled the editor'
    assert result['worst_frame_ms'] < 1500, 'Deferred startup work stalled the main thread'
