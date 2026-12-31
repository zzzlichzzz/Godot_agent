"""Compare the public API tools with the compiler of the selected installation."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from .test_mcp_feedback import mcp, ok
from .test_scene_plan_plugins import physical


pytestmark = pytest.mark.needs_live


def _version(project):
    binary = os.environ['GODOT_AGENT_GODOT_BIN']
    version = subprocess.check_output([binary, '--version'], cwd=project.parent, timeout=20, text=True)
    return version.strip().split('.stable')[0]


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                         ids=['source-server', 'installed-exe'])
@pytest.mark.parametrize('mcp', [True], indirect=True)
def test_api_checks_match_the_selected_compiler(mcp):
    client, project = mcp
    version = _version(project)
    current = tuple(map(int, version.split('.')[:2])) >= (4, 8)
    path = 'res://probe.gd'
    marker = project.parent / 'autoload-ran'
    (project / 'global.gd').write_text('extends Node\nfunc _init():\n\tFileAccess.open("' +
        marker.as_posix() + '", FileAccess.WRITE)\n', encoding='utf-8')
    with (project / 'project.godot').open('a', encoding='utf-8') as config:
        config.write('[autoload]\nGlobal="*res://global.gd"\n')
    expressions = [('self.get_node(".")', True), ('self.emit_signal("draw")', True),
                   ('self.get_node(".", # trailing comma\n\t)', True), ('self.get_node(".", "")', False),
                   ('self.call_deferred("set_text", "ready")', True),
                   ('self.get_rendered_font_size()', current), ('self.call_deferred()', False),
                   ('self.get_node()', False), ('self.missing()', False),
                   ('self.own()', True), ('super.own()', False)]
    for expr, valid in expressions:
        source = f'extends Label\nsignal local_signal\nfunc own():\n\tpass\nfunc probe():\n\t{expr}\n'
        (project / 'probe.gd').write_bytes(source.encode())
        before = physical(project)
        compiler = ok(client, 'verify', path=path, kinds=['headless'])
        assert compiler['checked'] and not compiler['unavailable'] and (not compiler['problems']) == valid, compiler
        direct = ok(client, 'api_check', path=path, content=source)
        static = ok(client, 'verify', path=path, kinds=['api'])
        assert physical(project) == before and not marker.exists()
        assert direct['checked'] and static['checked'] and direct['problems'] == static['problems']
        assert (not direct['problems']) == valid, (expr, direct)
        assert direct['cache_version'] == static['cache_version']
        assert direct['cache_version'].startswith(version + '-')


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                         ids=['source-server', 'installed-exe'])
@pytest.mark.parametrize('mcp', [True], indirect=True)
def test_connect_checks_known_and_missing_signals(mcp):
    client, project = mcp
    source = '''extends Label
 signal local_signal
func probe():
    self.connect("missing_self", Callable())
    self.connect("local_signal", Callable())
    super.connect("missing_super", Callable())
    super.connect("local_signal", Callable())
    connect("draw", Callable())
'''
    (project / 'probe.gd').write_bytes(source.encode())
    before = physical(project)
    result = ok(client, 'api_check', path='res://probe.gd', content=source)
    assert result['checked'] and result['base_class'] == 'Label'
    assert len(result['problems']) == 2, result
    assert 'missing_self' in result['problems'][0]
    assert 'missing_super' in result['problems'][1]
    assert physical(project) == before

    runtime_project = project.parent / 'connect-runtime'
    runtime_project.mkdir()
    (runtime_project / 'project.godot').write_text(
        'config_version=5\n[application]\nconfig/name="connect-runtime"\n', encoding='utf-8')
    runtime_script = '''extends SceneTree
signal known_signal
func _initialize():
    var missing = connect("missing_signal", Callable(self, "_handler"))
    var known = connect("known_signal", Callable(self, "_handler"))
    print("CONNECT_CODES:", missing, ":", known)
    quit()
func _handler():
    pass
'''
    (runtime_project / 'connect_probe.gd').write_text(runtime_script, encoding='utf-8')
    native = subprocess.run(
        [os.environ['GODOT_AGENT_GODOT_BIN'], '--headless', '--path', str(runtime_project),
         '--script', 'res://connect_probe.gd'], cwd=runtime_project.parent,
        capture_output=True, text=True, timeout=60)
    assert native.returncode == 0, native.stdout + native.stderr
    assert 'CONNECT_CODES:31:0' in native.stdout + native.stderr


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                         ids=['source-server', 'installed-exe'])
def test_api_uses_installed_classdb_even_with_a_stale_export(mcp):
    client, project = mcp
    guide = client.rpc('initialize')['instructions']
    assert 'Compare cache_version' in guide and 'cache_source' in guide
    assert 'not proof of a project error' in guide
    version = _version(project)
    current = tuple(map(int, version.split('.')[:2])) >= (4, 8)
    history = project / '.agent_history'
    history.mkdir()
    snapshot = history / 'godot_api_cache.json'
    for stored in (False, True):
        if stored:
            old = json.loads((Path(__file__).resolve().parents[3] / 'agent_api_cache/default_api_cache.json').read_bytes())
            old['godot_version'] = '4.0-stable (official)'
            old['classes']['Label']['methods']['stale_only'] = [0, 0]
            snapshot.write_text(json.dumps(old), encoding='utf-8')
        before = physical(project)
        result = ok(client, 'api', class_name='Label')
        methods = {m['name']: m for m in result['methods']}
        assert result['cache_version'].startswith(version + '-'), result['cache_version']
        assert result['cache_source'] == 'active_classdb'
        assert result['inherits'] == ['Label', 'Control', 'CanvasItem', 'Node', 'Object']
        assert {'text', 'visible'} <= set(result['properties'])
        assert {'resized', 'draw', 'visibility_changed'} <= set(result['signals'])
        expected_counts = {'4.6.3': (528, 127, 26), '4.8': (572, 144, 29)}
        engine_line = version.split('-')[0]
        if engine_line in expected_counts:
            assert (len(result['methods']), len(result['properties']), len(result['signals'])) == expected_counts[engine_line]
        assert ('get_rendered_font_size' in methods) == current and 'stale_only' not in methods
        for name, minimum in (('call_deferred', 1), ('emit_signal', 1), ('rpc_id', 2)):
            row = methods[name]
            assert (row['min_args'], row['max_args']) == (minimum, -1), row
            assert '...' in row['signature']
        assert methods['get_node']['max_args'] == 1
        assert physical(project) == before
