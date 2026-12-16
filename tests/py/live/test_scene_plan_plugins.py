"""Real stdio MCP/Godot regression; project-owned plugins stay inert in preview."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading

import pytest

from tests.py.transfer_t1.test_write import physical

ROOT = Path(__file__).resolve().parents[3]
PROJECT = ROOT / 'fixtures/corpus/assistant/write/cases/editor_plugins_project.godot'


@pytest.mark.needs_live
def test_overlay_editor_releases_its_tree_after_preview(tmp_path, monkeypatch):
    from python.substrate.engine.structural_overlay import EngineOverlay

    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    if not godot.is_file():
        pytest.skip('real Godot required; skip is not acceptance')
    project, profile = tmp_path / 'project', tmp_path / 'profile'
    project.mkdir()
    profile.mkdir()
    # Give the parent a disposable editor profile. The adapter, not the test
    # runner, must prevent either child from using it.
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_CONFIG_HOME',
                'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'DOTNET_CLI_HOME'):
        monkeypatch.setenv(key, str(profile))
    (project / 'project.godot').write_bytes(b'config_version=5\n')
    before = physical(project)
    phases = []
    caches = []

    def observe(argv, **options):
        # Capture only in this test: the client must never receive the process log.
        result = subprocess.run([argv[0], '--verbose', *argv[1:]], **options)
        phases.append((result.returncode, result.stdout))
        home = Path(options['env']['HOME'])
        caches.extend(path for path in home.rglob('editor_doc_cache-*.res') if path.stat().st_size)
        return result

    overlay = EngineOverlay(project, tmp_path / 'state', ROOT, godot_bin=godot, runner=observe)
    changes, _ = overlay.prepare(dict(action='create_scene', scene='res://result.tscn',
                                      root=dict(name='Probe', type='Node'), operations=[]))
    assert b'name="Probe"' in changes[0]['after_bytes'] and physical(project) == before
    assert overlay.last_report['editor_hint'] and overlay.last_report['editor_interface']
    assert len(phases) == 2
    assert not physical(profile), 'Preview wrote to the parent editor profile'
    assert len(caches) == 2 and caches[0] != caches[1]
    assert all(cache.is_relative_to(overlay.state) and not cache.exists() for cache in caches)
    for code, log in phases:
        assert code == 0 and b'Godot Engine v' in log
        assert b'Leaked instance: SceneTree:' not in log and b'Leaked instance: Window:' not in log
        assert b'RID allocations' not in log and b'ObjectDB instances' not in log
        assert b'Parameter "singleton" is null' not in log and b'A Thread object is being destroyed' not in log


class Stdio:
    def __init__(self, project, state, log, executable=None):
        self.log = log.open('w', encoding='utf-8')
        command = [str(executable), '--mcp'] if executable else [
            sys.executable, '-m', 'python.channels.mcp.stdio']
        self.process = subprocess.Popen(
            [*command, '--project', str(project), '--state', str(state)], cwd=ROOT,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8'),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
            text=True, encoding='utf-8')
        self.lines = queue.Queue()

        def read_lines():
            for line in self.process.stdout:
                self.lines.put(line)
            self.lines.put(None)

        self.reader = threading.Thread(target=read_lines, daemon=True)
        self.reader.start()
        self.sequence = 0

    def rpc(self, method, **params):
        self.sequence += 1
        self.process.stdin.write(json.dumps(dict(
            jsonrpc='2.0', id=self.sequence, method=method, params=params)) + '\n')
        self.process.stdin.flush()
        line = self.lines.get(timeout=60)
        assert line is not None, f'MCP exited before replying: {self.log.name}'
        response = json.loads(line)
        assert response.get('id') == self.sequence and 'result' in response, response
        return response['result']

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=10)
        self.reader.join(timeout=5)
        self.process.stdout.close()
        self.log.close()


@pytest.mark.needs_live
@pytest.mark.parametrize('packaged', [False, True], ids=['source', 'installed-exe'])
def test_scene_resource_and_settings_with_project_local_editor_plugins(tmp_path, packaged):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    executable = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', '')) if packaged else None
    if not godot.is_file() or (packaged and not executable.is_file()):
        pytest.skip('real Godot and explicit installed EXE required; skip is not acceptance')
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'project.godot').write_bytes(
        PROJECT.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
    (project / 'material.tres').write_bytes(
        b'[gd_resource type="StandardMaterial3D" format=3 uid="uid://cyncsb"]\n\n'
        b'[resource]\nroughness = 0.8\n')
    for relative in ('addons/godot_agent', 'editor/voxel_atlas_refresh'):
        plugin = project / relative
        plugin.mkdir(parents=True)
        (plugin / 'plugin.cfg').write_bytes(
            b'[plugin]\nname="Isolation canary"\ndescription="Must not run"\n'
            b'author="Test"\nversion="1"\nscript="editor.gd"\n')
        (plugin / 'editor.gd').write_bytes(
            b'@tool\nextends EditorPlugin\nfunc _enter_tree():\n'
            b'\tFileAccess.open("res://plugin-ran.txt", FileAccess.WRITE).store_string("unsafe")\n')
    before = physical(project)
    state = tmp_path / 'state'
    client = Stdio(project, state, tmp_path / 'mcp.log', executable)

    def call(tool, **arguments):
        reply = client.rpc('tools/call', name=tool, arguments=arguments)
        return json.loads(reply['content'][0]['text'])

    def ok(tool, **arguments):
        result = call(tool, **arguments)
        assert result['ok'], result
        return result['result']

    def preview(action, path):
        snapshot = physical(project)
        plan = ok('assistant_plan', action=action)
        assert physical(project) == snapshot
        assert [row['path'] for row in plan['diffs']] == [path]
        assert not (project / 'plugin-ran.txt').exists()
        return plan

    def confirm(plan, approved=True):
        return ok('assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=approved)

    def rollback(plan, receipt, snapshot):
        undone = ok('assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
        assert undone['state'] == 'ROLLED_BACK' and physical(project) == snapshot

    scene = 'res://test.tscn'
    create = dict(action='create_scene', scene=scene,
                  root=dict(name='Test', type='Node2D'), operations=[])
    try:
        client.rpc('initialize', clientInfo=dict(name='Isolated scene plugin regression', version='1'))
        assert 'assistant_plan' in {tool['name'] for tool in client.rpc('tools/list')['tools']}
        rejected = preview(create, scene)
        assert confirm(rejected, False)['state'] == 'REJECTED' and physical(project) == before
        stale = preview(create, scene)
        foreign = project / 'test.tscn'
        foreign.write_bytes(b'foreign creation\r\n')
        snapshot = physical(project)
        conflict = call('assistant_confirm', plan_id=stale['plan_id'], digest=stale['digest'], approved=True)
        assert not conflict['ok'] and conflict['kind'] == 'stale_plan' and physical(project) == snapshot, conflict
        foreign.unlink()
        created = preview(create, scene)
        receipt = confirm(created)
        assert receipt['state'] == 'COMMITTED'
        assert b'name="Test"' in (project / 'test.tscn').read_bytes()
        assert {k: v for k, v in physical(project).items() if k != 'test.tscn'} == before
        with_scene = physical(project)
        actions = [
            (dict(action='edit_scene', scene=scene, operations=[dict(
                op='add_node', parent='.', name='Marker', type='Marker2D')]), scene, b'name="Marker"'),
            (dict(action='edit_resource', resource='res://material.tres', operations=[dict(
                op='set_property', target=[], property='roughness',
                value=dict(type='float', value=0.5))]), 'res://material.tres', b'roughness = 0.5'),
            (dict(action='edit_project_settings', operations=[dict(
                op='add_input_action', name='agent_test', deadzone=0.2)]),
             'res://project.godot', b'agent_test={'),
        ]
        for action, path, expected in actions:
            plan = preview(action, path)
            applied = confirm(plan)
            assert applied['state'] == 'COMMITTED'
            after = physical(project)
            assert expected in after[path[6:]]
            assert {k: v for k, v in after.items() if k != path[6:]} == {
                k: v for k, v in with_scene.items() if k != path[6:]}
            if path == 'res://project.godot':
                plugins = before['project.godot'].split(b'[editor_plugins]', 1)[1].split(b'[rendering]', 1)[0]
                assert b'[editor_plugins]' + plugins in after['project.godot']
                assert after['project.godot'].count(b'[editor_plugins]') == 1
                assert b'_t1_overlay' not in after['project.godot']
                # Repeating the same setting does not call ProjectSettings.save().
                # The temporary registration must not become a proposed change.
                repeat = ok('assistant_plan', action=action)
                assert repeat['state'] == 'ALREADY_SATISFIED' and repeat['steps_count'] == 0
                assert repeat['diffs'] == [] and physical(project) == after
            rollback(plan, applied, with_scene)
        rollback(created, receipt, before)
    finally:
        client.close()
    assert client.process.returncode == 0, client.log.name
