"""Real editor F5/F6 launch, engine Logger and stdio MCP, only disposable projects."""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from tests.py.live.test_mcp_feedback import call, ok
from tests.py.live.test_scene_plan_plugins import ROOT, Stdio

pytestmark = pytest.mark.needs_live


def _fixture(project):
    addon = project / 'addons' / 'godot_agent'
    shutil.copytree(ROOT / 'editor', addon / 'editor')
    (addon / 'plugin.cfg').write_bytes((ROOT / 'plugin.cfg').read_bytes().replace(b'agent_entry.gd', b'test_entry.gd'))
    (addon / 'editor' / 'native' / 'test_entry.gd').write_text('''@tool
extends "agent_entry.gd"
var _action := ""
func _build_dock() -> void: pass
func _run_scene(scene: String, args: PackedStringArray) -> PackedStringArray:
	var result := super._run_scene(scene, args)
	var log_path := OS.get_environment("GODOT_AGENT_DIAGNOSTICS_TEST_GAME_LOG")
	result.append_array(PackedStringArray(["--headless", "--log-file", log_path]))
	print("DIAGNOSTICS_LAUNCH ", scene, " ", result)
	return result
func _report_entry_ready() -> void:
	super._report_entry_ready()
	print("DIAGNOSTICS_VERSION ", Engine.get_version_info()["string"])
	if _mcp_diagnostics != null:
		_check_args()
	var timer := Timer.new()
	add_child(timer)
	timer.timeout.connect(_test_action)
	timer.start(0.1)
	print("DIAGNOSTICS_EDITOR_READY")
func _check_args() -> void:
	var scene := "res://main.tscn"
	for option in ["--script", "-s", "--script=x", "--main-loop", "--main-loop=x", "--scene", "--scene=x"]:
		var original := PackedStringArray([option, "x", "--", "a"])
		if super._run_scene(scene, original.duplicate()) != original: return
		if _mcp_diagnostics.call("snapshot", true).runtime.status != "custom_launch": return
	if not super._run_scene("user://invalid.tscn", PackedStringArray()).is_empty(): return
	var setting := "application/run/main_loop_type"
	var previous = ProjectSettings.get_setting(setting)
	ProjectSettings.set_setting(setting, "CustomLoop")
	var custom := super._run_scene(scene, PackedStringArray(["--verbose"]))
	ProjectSettings.set_setting(setting, previous)
	if custom != PackedStringArray(["--verbose"]): return
	if _mcp_diagnostics.call("snapshot", true).runtime.status != "custom_main_loop": return
	for marker in ["--", "++"]:
		var original := PackedStringArray(["--verbose", marker, "--script", "arg"])
		var wrapped := super._run_scene(scene, original.duplicate())
		if wrapped.size() != 8 or wrapped[0] != "--verbose" or wrapped[1] != "--script": return
		if wrapped[3] != "--scene" or wrapped[4] != scene or wrapped.slice(5) != original.slice(1): return
	print("DIAGNOSTICS_ARGS_OK")
func _test_action() -> void:
	var path := OS.get_environment("GODOT_AGENT_DIAGNOSTICS_TEST_ACTION")
	if not FileAccess.file_exists(path): return
	var action := FileAccess.get_file_as_string(path)
	if action == _action: return
	_action = action
	print("DIAGNOSTICS_ACTION ", action)
	if action in ["main", "again"]: EditorInterface.play_main_scene()
	elif action == "current": EditorInterface.play_custom_scene("res://second.tscn")
	elif action == "parse": EditorInterface.play_custom_scene("res://parse.tscn")
	elif action == "isolation":
		var session: int = _mcp_diagnostics.get("_session_id")
		var run: String = _mcp_diagnostics.get("_run_id")
		if run.is_empty() or _mcp_diagnostics.call("snapshot", true).runtime.run_id == run: return
		var payload := {"protocol": 1, "run_id": run, "sequence": 999,
			"items": [{"type": 1, "message": "foreign-snapshot"}]}
		_mcp_diagnostics.call("_capture", "godot_agent_diagnostics:snapshot", [payload], session + 1)
		payload.run_id = "stale-run"
		_mcp_diagnostics.call("_capture", "godot_agent_diagnostics:snapshot", [payload], session)
		payload.run_id = run
		payload.sequence = 0
		_mcp_diagnostics.call("_capture", "godot_agent_diagnostics:snapshot", [payload], session)
		print("DIAGNOSTICS_ISOLATION_DONE")
	elif action == "stop": EditorInterface.stop_playing_scene()
	elif action == "emit": pass
	elif action == "quit":
		if EditorInterface.is_playing_scene(): EditorInterface.stop_playing_scene()
		get_tree().quit()
''', encoding='utf-8')
    (project / 'editor_fixture.gd').write_text('''@tool
extends Node
var _emitted := false
func _ready() -> void:
	if not Engine.is_editor_hint(): return
	var timer := Timer.new()
	add_child(timer)
	timer.timeout.connect(_poll)
	timer.start(0.1)
func _poll() -> void:
	var path := OS.get_environment("GODOT_AGENT_DIAGNOSTICS_TEST_ACTION")
	if not _emitted and FileAccess.get_file_as_string(path) == "emit":
		_emitted = true
		push_warning("editor-diagnostic-canary")
''', encoding='utf-8')
    (project / 'project.godot').write_text('''config_version=5
[application]
config/name="MCP diagnostics fixture"
run/main_scene="res://main.tscn"
[rendering]
renderer/rendering_method="gl_compatibility"
[editor_plugins]
enabled=PackedStringArray("res://addons/godot_agent/plugin.cfg")
''', encoding='utf-8')
    for name in ('main', 'second', 'parse'):
        (project / (name + '.tscn')).write_text(
            '[gd_scene load_steps=3 format=3]\n[ext_resource type="Script" path="res://'+name+'.gd" id="1"]\n'
            '[ext_resource type="Script" path="res://editor_fixture.gd" id="2"]\n'
            '[node name="DiagnosticGame" type="Node"]\nscript = ExtResource("1")\n'
            '[node name="EditorFixture" type="Node" parent="."]\nscript = ExtResource("2")\n', encoding='utf-8')
    (project / 'main.gd').write_text('''extends Node
func _ready() -> void:
	print("print-output-must-not-cross-mcp")
	push_warning("runtime-warning-canary")
	call_deferred("_old_api")
func _old_api() -> void:
	call("removed_legacy_api_canary")
''', encoding='utf-8')
    (project / 'broken.gd').write_text('extends Node\nfunc broken(:\n', encoding='utf-8')
    (project / 'parse.gd').write_text('''extends Node
func _ready() -> void:
	load("res://broken.gd")
''', encoding='utf-8')
    (project / 'second.gd').write_text('''extends Node
func _ready() -> void:
	for index in range(80):
		push_warning("second-warning-%d" % index)
''', encoding='utf-8')


def _wait(predicate, editor, log, description, timeout=35):
    deadline = time.monotonic() + timeout
    while editor.poll() is None and time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.1)
    logs = [p.read_text(encoding='utf-8', errors='replace') for p in (log, log.with_name('game.log')) if p.exists()]
    pytest.fail(description + '\n' + '\n'.join(logs))


def _before(project):
    return {p.relative_to(project).as_posix(): p.read_bytes() for p in project.rglob('*')
            if p.is_file() and '.godot' not in p.relative_to(project).parts}


@pytest.mark.parametrize('reason', ['no_module', 'diagnostics_disabled', 'editor_state_unavailable', 'no_bridge'])
def test_standalone_diagnostics_setup_is_actionable_without_exposing_local_state(tmp_path, monkeypatch, reason):
    project, exchange = tmp_path / 'Private project', tmp_path / 'Private exchange'
    project.mkdir()
    exchange.mkdir()
    (project / 'project.godot').write_bytes(b'config_version=5\n')
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    monkeypatch.setenv('GODOT_AGENT_MCP_DIAGNOSTICS', '1')
    monkeypatch.setenv('GODOT_AGENT_MCP_EDITOR_STATE', str(exchange))
    if reason == 'no_module':
        monkeypatch.delenv('GODOT_AGENT_MCP_EDITOR_STATE')
    elif reason == 'diagnostics_disabled':
        monkeypatch.delenv('GODOT_AGENT_MCP_DIAGNOSTICS')
    elif reason == 'editor_state_unavailable':
        monkeypatch.setenv('GODOT_AGENT_MCP_EDITOR_STATE', str(project))
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log')
    try:
        guide = client.rpc('initialize')['instructions']
        tools = client.rpc('tools/list')['tools']
        context, = [tool for tool in tools if tool['name'] == 'context']
        assert not list(exchange.iterdir())
        data = ok(client, 'context', sections=['diagnostics'])
        assert data['sections'] == {} and data['unavailable'] == [dict(name='diagnostics', reason=reason)]
        if reason != 'no_bridge':
            assert not list(exchange.iterdir())
        assert not list(exchange.rglob('*.json')) and not list(project.glob('mcp-*'))
        assert 'Private project' not in str(data) and 'Private exchange' not in str(data)
        assert str(tmp_path) not in str(data) + guide + str(context)
        assert reason in context['description']
    finally:
        client.close()


@pytest.mark.parametrize('enabled', [False, True], ids=['default-off', 'opt-in'])
@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_real_editor_game_diagnostics_are_explicit_bounded_and_run_bound(tmp_path, monkeypatch, enabled,
                                                                       feedback_executable):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    if not godot.is_file():
        pytest.skip('real Godot required; skip is not acceptance')
    project = tmp_path / 'Игра с пробелами'
    exchange = tmp_path / 'exchange'
    exchange.mkdir()
    _fixture(project)
    before = _before(project)
    monkeypatch.setenv('GODOT_AGENT_MCP_EDITOR_STATE', str(exchange))
    monkeypatch.setenv('GODOT_AGENT_MCP_DIAGNOSTICS', '1')
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    client = Stdio(project, tmp_path / 'mcp-state', tmp_path / 'mcp.log', feedback_executable)
    env = dict(os.environ, GODOT_AGENT_DIAGNOSTICS_TEST_ACTION=str(tmp_path / 'action.txt'),
               GODOT_AGENT_DIAGNOSTICS_TEST_GAME_LOG=str(tmp_path / 'game.log'))
    if not enabled:
        env.pop('GODOT_AGENT_MCP_DIAGNOSTICS', None)
    for key in ('HOME', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME'):
        env[key] = str(tmp_path / 'editor-home')
    log = tmp_path / 'editor.log'
    editor = None
    action = tmp_path / 'action.txt'
    def get():
        data = ok(client, 'context', sections=['diagnostics'])
        (tmp_path / 'snapshot.json').write_text(json.dumps(data), encoding='utf-8')
        return data
    def has_text(text):
        data = get()['sections'].get('diagnostics', {})
        return data if text in json.dumps(data) else None
    try:
        assert 'diagnostics' not in ok(client, 'context')['sections']
        editor = subprocess.Popen([str(godot), '--headless', '--editor', '--path', str(project),
                                   '--log-file', str(log), 'res://main.tscn'], env=env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _wait(lambda: log.exists() and 'DIAGNOSTICS_EDITOR_READY' in log.read_text(encoding='utf-8'),
              editor, log, 'Native entry did not load')
        action.write_text('emit', encoding='utf-8')
        if not enabled:
            assert get()['unavailable'] == [dict(name='diagnostics', reason='diagnostics_disabled')]
            return
        assert 'diagnostics' in get()['sections'], get()
        assert 'DIAGNOSTICS_ARGS_OK' in log.read_text(encoding='utf-8')
        _wait(lambda: has_text('editor-diagnostic-canary'), editor, log, 'Editor warning missing')
        for names in (['tools', 'diagnostics'], [' diagnostics '], ['diagnostics', 'runtime']):
            refusal = call(client, 'context', sections=names, include_sources=True)
            assert refusal['kind'] == 'invalid_input' and 'canary' not in str(refusal)
        plain = ok(client, 'context', sections=['editor', 'tools', 'runtime'], include_sources=True)
        assert plain['available'] == ['editor', 'runtime', 'tools'] and 'canary' not in str(plain)
        with monkeypatch.context() as patch:
            patch.delenv('GODOT_AGENT_MCP_DIAGNOSTICS')
            off = Stdio(project, tmp_path / 'off-state', tmp_path / 'off.log', feedback_executable)
            try:
                absent = ok(off, 'context', sections=['diagnostics'], include_sources=True)
                assert absent['unavailable'] == [dict(name='diagnostics', reason='diagnostics_disabled')]
                assert absent['sources'] == {'diagnostics': 'local_editor'} and 'canary' not in str(absent)
            finally:
                off.close()
        action.write_text('main', encoding='utf-8')
        first = _wait(lambda: has_text('removed_legacy_api_canary'), editor, log, 'Runtime error missing')
        assert first['runtime'] == dict(running=True, status='paused', run_id=first['runtime']['run_id'])
        assert len(first['runtime']['run_id']) == 32
        runtime = [i for i in first['items'] if i['source'] == 'runtime']
        assert any(i['kind'] == 'warning' and i['message'] == 'runtime-warning-canary' for i in runtime)
        assert any(i['kind'] == 'script_error' and 'removed_legacy_api_canary' in i['message'] for i in runtime)
        assert 'print-output-must-not-cross-mcp' not in json.dumps(first)
        assert first['engine_version']
        assert 'DIAGNOSTICS_VERSION ' + first['engine_version'] in log.read_text(encoding='utf-8').splitlines()
        other = tmp_path / 'other'
        other.mkdir()
        (other / 'project.godot').write_bytes(b'config_version=5\n')
        other_client = Stdio(other, tmp_path / 'other-state', tmp_path / 'other.log', feedback_executable)
        try:
            absent = ok(other_client, 'context', sections=['diagnostics'])
            assert absent['unavailable'] == [dict(name='diagnostics', reason='no_bridge')]
            assert 'canary' not in json.dumps(absent)
        finally:
            other_client.close()
        action.write_text('isolation', encoding='utf-8')
        _wait(lambda: 'DIAGNOSTICS_ISOLATION_DONE' in log.read_text(encoding='utf-8'),
              editor, log, 'Session isolation check missing')
        replay = ok(client, 'context', sections=['diagnostics'], if_revision={'diagnostics': first['revision']})
        assert replay['sections']['diagnostics'] == dict(revision=first['revision'], unchanged=True)
        action.write_text('stop', encoding='utf-8')
        stopped = _wait(lambda: (d if (d := get()['sections'].get('diagnostics', {})).get('runtime') ==
                                 dict(running=False, status='stopped', run_id=first['runtime']['run_id']) else None),
                        editor, log, 'Stop state missing')
        assert 'removed_legacy_api_canary' in json.dumps(stopped)
        action.write_text('again', encoding='utf-8')
        _wait(lambda: log.read_text(encoding='utf-8').count('DIAGNOSTICS_LAUNCH') == 2,
              editor, log, 'Repeated F5 scene did not launch')
        repeated = _wait(lambda: has_text('removed_legacy_api_canary'), editor, log,
                         'Repeated runtime error missing')
        repeated_runtime = [item for item in repeated['items'] if item['source'] == 'runtime']
        assert repeated_runtime == runtime
        assert repeated['runtime']['running'] is True and repeated['runtime']['status'] == 'paused'
        assert repeated['runtime']['run_id'] != first['runtime']['run_id']
        assert repeated['revision'] != first['revision'], 'Identical errors from a new run need fresh provenance'
        stale_revision = ok(client, 'context', sections=['diagnostics'],
                            if_revision={'diagnostics': first['revision']})['sections']['diagnostics']
        assert stale_revision['runtime'] == repeated['runtime'] and not stale_revision.get('unchanged')
        action.write_text('stop', encoding='utf-8')
        _wait(lambda: (d if (d := get()['sections'].get('diagnostics', {})).get('runtime') ==
                       dict(running=False, status='stopped', run_id=repeated['runtime']['run_id']) else None), editor, log,
              'Repeated scene did not stop')
        action.write_text('current', encoding='utf-8')
        second = _wait(lambda: (d if 'second-warning-79' in json.dumps(d := get()['sections'].get('diagnostics', {}))
                                and d['runtime']['status'] == 'capturing' else None),
                       editor, log, 'Second F6 scene missing')
        assert second['runtime']['running'] is True and second['runtime']['status'] == 'capturing'
        assert second['runtime']['run_id'] != repeated['runtime']['run_id']
        assert len(second['items']) == 32 and second['dropped'] >= 48
        assert 'removed_legacy_api_canary' not in json.dumps(second)
        assert 'runtime-warning-canary' not in json.dumps(second)
        action.write_text('stop', encoding='utf-8')
        _wait(lambda: has_text('stopped'), editor, log, 'Second scene did not stop')
        action.write_text('parse', encoding='utf-8')
        parsed = _wait(lambda: has_text('Parser Error:'), editor, log, 'Runtime parse error missing')
        assert parsed['runtime']['running'] is True and parsed['runtime']['status'] == 'paused'
        assert parsed['runtime']['run_id'] != second['runtime']['run_id']
        assert any(i['source'] == 'runtime' and i['kind'] == 'script_error' and 'Parser Error:' in i['message']
                   and i['location'] == dict(path='res://broken.gd', line=2, function='') for i in parsed['items']), parsed
        assert 'second-warning' not in json.dumps(parsed)
        assert 'func broken(' not in json.dumps(parsed)
        action.write_text('stop', encoding='utf-8')
        _wait(lambda: has_text('stopped'), editor, log, 'Paused parser scene did not stop')
        assert not list(exchange.rglob('*.json'))
    finally:
        if editor is not None:
            action.write_text('quit', encoding='utf-8')
            try:
                editor.wait(timeout=12)
            except subprocess.TimeoutExpired:
                editor.terminate()
                editor.wait(timeout=10)
        client.close()
        after = _before(project)
        assert all(after.get(p) == data for p, data in before.items()), 'Existing project bytes changed'
        assert all(p.endswith('.gd.uid') and data.startswith(b'uid://') for p, data in after.items() if p not in before)
