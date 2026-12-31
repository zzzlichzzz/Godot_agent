"""One editor agent across selection changes, two scenes and two Godot processes."""
import time

import pytest

from python.runtime.bootstrap import build_agent
from python.substrate.editor.client import PORT_FILE_ENV
from tests.py.live import test_editor_branch_live as live
from tests.py.live.test_editor_branch_live import modular_editor_project


pytestmark = pytest.mark.needs_live

PROBE = '''
var _previous := ""
var _opening := false
func _process(_dt: float) -> void:
    if not FileAccess.file_exists("res://probe.txt"): return
    var pick := FileAccess.get_file_as_string("res://probe.txt")
    if pick == _previous: return
    var scene := EditorInterface.get_edited_scene_root()
    if scene == null: return
    if pick == "open" and scene.name != &"second":
        if not _opening:
            _opening = true
            EditorInterface.open_scene_from_path("res://second.tscn")
        return
    if not _opening and scene.name != &"first": return
    if pick == "A" or pick == "B":
        EditorInterface.get_selection().clear()
        EditorInterface.get_selection().add_node(scene.get_node(pick))
    _previous = pick
    print("SELECTED ", scene.name, " ", pick)
'''.replace('    ', '\t')


def _select(proc, log, path, scene, pick):
    start = len(log)
    path.write_text(pick, encoding='utf-8')
    deadline = time.monotonic() + live.SCENE_TIMEOUT
    while time.monotonic() < deadline and proc.poll() is None:
        if f'SELECTED {scene} {pick}' in log[start:]:
            return
        time.sleep(0.05)
    pytest.fail('Editor selection did not change: ' + str(log[-12:]))


def _context(agent, reason=None):
    answer = agent.call('context', dict(sections=['editor', 'tools'], include_sources=True))
    assert answer['ok'], answer
    result = answer['result']
    assert result['sources'] == {'editor': 'editor_bridge', 'tools': 'registry'}
    if reason:
        assert result['unavailable'] == [dict(name='editor', reason=reason)]
        assert set(result['sections']) == {'tools'} and '/root/' not in str(result)
        return
    assert result['available'] == ['editor', 'tools'] and not result['unavailable']
    return result['sections']['editor']


def test_agent_follows_current_editor_only(tmp_path, monkeypatch, modular_editor_project):
    godot = live._binary()
    if godot is None:
        pytest.skip('real editor required')
    root, port = live.PROJECT, live._port_file()
    other = tmp_path / 'other'
    other.mkdir()
    (other / 'project.godot').write_bytes(b'config_version=5\n')
    monkeypatch.setenv(PORT_FILE_ENV, str(port))
    with (root / 'addons/godot_agent/plugin.gd').open('a', encoding='utf-8') as script:
        script.write(PROBE)
    for name in ('first', 'second'):
        (root / (name + '.tscn')).write_text(
            f'[gd_scene format=3]\n[node name="{name}" type="Node"]\n'
            '[node name="A" type="Node" parent="."]\n[node name="B" type="Node" parent="."]\n', encoding='utf-8')
    agents = [build_agent(p, profile='editor', state_dir=tmp_path / ('state-' + p.name)) for p in (root, other)]
    current, foreign = agents
    probe = root / 'probe.txt'
    for picks in (['A', 'B', 'open', 'A'], ['B']):
        port.unlink(missing_ok=True)
        probe.unlink(missing_ok=True)
        proc, lines, log = live._start_editor(godot, 'res://first.tscn')
        try:
            live._wait_port(port, lines, log)
            scene = 'first'
            for pick in picks:
                if pick == 'open':
                    scene = 'second'
                _select(proc, log, probe, scene, pick)
                snapshot = _context(current)
                active = 'res://' + scene + '.tscn'
                assert [s['path'] for s in snapshot['open_scenes'] if s['active']] == [active]
                selected = snapshot['selection']
                if pick == 'open':
                    assert selected['node_path'] is None and selected['scene'] is None
                else:
                    assert selected['node_path'] == f'/root/{scene}/{pick}' and selected['scene'] == active
            _context(foreign, 'wrong_project')
        finally:
            live._stop(proc)
        _context(current, 'engine_down' if port.exists() else 'no_bridge')
