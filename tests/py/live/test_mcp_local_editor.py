"""Real headless editor exchange with the native entry and a disposable project."""
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from tests.py.live.test_mcp_feedback import call, ok
from tests.py.live.test_scene_plan_plugins import ROOT, Stdio


@pytest.mark.needs_live
@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_local_editor_context_is_explicit_revisioned_and_project_bound(tmp_path, monkeypatch, feedback_executable):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    if not godot.is_file():
        pytest.skip('real Godot required')
    if godot.name.endswith('_console.exe'):
        godot = godot.with_name(godot.name.removesuffix('_console.exe') + '.exe')
    project = tmp_path / 'project'
    other = tmp_path / 'other'
    exchange = tmp_path / 'exchange'
    for folder in (exchange, other):
        folder.mkdir()
    monkeypatch.setenv('GODOT_AGENT_MCP_EDITOR_STATE', str(exchange))
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    _install_test_editor(project)
    (other / 'project.godot').write_bytes(b'config_version=5\n')
    log = tmp_path / 'godot.log'
    env = dict(os.environ)
    for key in ('HOME', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME'):
        env[key] = str(tmp_path / 'editor-home')
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log', feedback_executable)
    editor = None
    try:
        result = ok(client, 'context')
        assert 'sources' not in result
        assert not {'editor', 'runtime', 'editor_metadata'}.intersection(result['sections'])
        default = ok(client, 'context', include_sources=True)
        assert default['sources'] == dict(project='fs', tools='registry', architecture='fs', editor='none', runtime='none')
        assert default['sections'] == result['sections']
        mixed = call(client, 'context', sections=['editor', 'editor_metadata'], path='res://gone.tscn')
        assert mixed['kind'] == 'invalid_input'
        assert not list(exchange.iterdir())
        editor = subprocess.Popen([str(godot), '--headless', '--editor', '--path', str(project),
                                   '--log-file', str(log), 'res://open.tscn'], env=env,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        state = _wait_for_editor(client, editor, log)
        first = state['editor']
        assert first == {'current_scene': 'res://open.tscn', 'open_scenes': ['res://open.tscn'],
                         'selected_nodes': ['Marker'], 'revision': first['revision']}
        assert state['runtime'] == {'running': False, 'revision': state['runtime']['revision']}

        revisions = {name: item['revision'] for name, item in state.items()}
        answer = ok(client, 'context', sections=['editor', 'runtime'], if_revision=revisions, include_sources=True)
        assert answer['sources'] == dict(editor='local_editor', runtime='local_editor')
        replay = answer['sections']
        assert replay == {name: {'revision': rev, 'unchanged': True} for name, rev in revisions.items()}
        changed = ok(client, 'context', sections=['editor'], if_revision={'editor': '0' * 64})
        assert changed['sections']['editor'] == first

        metadata = project / '.godot' / 'editor' / 'project_metadata.cfg'
        metadata.parent.mkdir(parents=True, exist_ok=True)
        raw = (b'[recent_files]\nscenes=["res://gone.tscn", "res://another.tscn"]\n'
               b'; "res://comment.tscn"\nnotes="private canary"\n')
        metadata.write_bytes(raw)
        for path, found in [('gone.tscn', True), ('one.tscn', False), ('comment.tscn', False)]:
            reply = ok(client, 'context', sections=['editor_metadata'], path='res://' + path)
            assert reply['sections'] == {'editor_metadata': {'referenced': found}}
        assert metadata.read_bytes() == raw
        denied = call(client, 'context', sections=['editor_metadata'], path='res://../outside.tscn')
        assert denied['kind'] == 'denied'

        other_client = Stdio(other, tmp_path / 'other-state', tmp_path / 'other-mcp.log', feedback_executable)
        try:
            absent = ok(other_client, 'context', sections=['tools', 'project', 'editor'], include_sources=True)
            assert absent['unavailable'] == [{'name': 'editor', 'reason': 'no_bridge'}]
            assert absent['available'] == ['project', 'tools']
            assert absent['sources'] == dict(project='fs', tools='registry', editor='local_editor')
        finally:
            other_client.close()
        assert not list(exchange.rglob('*.json'))
    finally:
        if editor is not None:
            editor.terminate()
            editor.wait(timeout=10)
        client.close()


def _install_test_editor(project):
    addon = project / 'addons' / 'godot_agent'
    shutil.copytree(ROOT / 'editor', addon / 'editor')
    # Run the actual agent entry/lifetime without starting the panel/HTTP server.
    (addon / 'editor' / 'native' / 'test_entry.gd').write_bytes(
        b'@tool\nextends "agent_entry.gd"\n'
        b'func _enter_tree() -> void:\n\tsuper._enter_tree()\n\tscene_changed.connect(_select)\n'
        b'func _build_dock() -> void:\n\tpass\n'
        b'func _select(root: Node) -> void:\n'
        b'\tif root != null and root.has_node("Marker"):\n'
        b'\t\tEditorInterface.get_selection().add_node(root.get_node("Marker"))\n')
    (addon / 'plugin.cfg').write_bytes(
        (ROOT / 'plugin.cfg').read_bytes().replace(b'agent_entry.gd', b'test_entry.gd'))
    (project / 'project.godot').write_bytes(
        b'config_version=5\n[application]\nconfig/name="Local MCP editor test"\n'
        b'[editor_plugins]\nenabled=PackedStringArray("res://addons/godot_agent/plugin.cfg")\n')
    (project / 'open.tscn').write_bytes(
        b'[gd_scene format=3]\n\n[node name="Open" type="Node2D"]\n\n'
        b'[node name="Marker" type="Marker2D" parent="."]\n')


def _wait_for_editor(client, editor, log):
    deadline = time.monotonic() + 18
    while editor.poll() is None and time.monotonic() < deadline:
        state = ok(client, 'context', sections=['editor', 'runtime'])['sections']
        if state.get('editor', {}).get('selected_nodes') == ['Marker'] and 'runtime' in state:
            return state
        time.sleep(0.1)
    pytest.fail('Editor did not answer with the selected node:\n' +
                (log.read_text(encoding='utf-8') if log.exists() else '(no Godot log)'))
