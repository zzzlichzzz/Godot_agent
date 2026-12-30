"""C# checks and edit paths without an explicit owner fail closed."""
import sys

import pytest

from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy
from tests.py.context.ask_composition import isolated_activation


def test_rename_rejects_csharp_locator_before_index_access():
    from python.modules.code_intel.usages import app

    class Context:
        path_policy = PathPolicy()

        def port(self, name):
            raise AssertionError("rename refusal accessed %s" % name)

    with pytest.raises(AppError) as caught:
        app.call("analyze_rename", {
            "kind": "function", "old_name": "Step", "new_name": "Advance",
            "declaration": "res://Player.cs:4",
        }, Context())
    assert caught.value.kind == "invalid_input"
    assert "GDScript" in str(caught.value)


@pytest.mark.parametrize("field,value", [
    ("declaration", "res://Player.cs:4"),
    ("exclude", ["res://Player.cs:4"]),
])
def test_write_preview_rejects_csharp_locators(field, value):
    from python.modules.editing.write_preview.domain.core import build_request

    args = {"kind": "function", "old_name": "Step", "new_name": "Advance",
            "declaration": "res://Player.gd:4", "exclude": []}
    args[field] = value
    with pytest.raises(AppError) as caught:
        build_request(args)
    assert caught.value.kind == "invalid_input"


def test_scene_attachment_rejects_csharp_without_changing_project(tmp_path, monkeypatch):
    from python.substrate.llm.parsers import text_sanitize
    monkeypatch.setitem(sys.modules, "text_sanitize", text_sanitize)
    from python.substrate.project import project_tools

    monkeypatch.setitem(sys.modules, "project_tools", project_tools)
    from python.substrate.editing.scene_actions import SceneActionError, normalize_action

    scene = tmp_path / "level.tscn"
    script = tmp_path / "Player.cs"
    scene.write_bytes(b"[gd_scene format=3]\n\n[node name=\"Root\" type=\"Node\"]\n")
    script.write_bytes(b"class Player {}\r\n")
    before = scene.read_bytes(), script.read_bytes()
    action = {"action": "edit_scene", "scene": "res://level.tscn", "operations": [
        {"op": "attach_script", "node": ".", "script": "res://Player.cs"},
    ]}
    with pytest.raises(SceneActionError, match=r"script должен быть res:// путём к \.gd"):
        normalize_action(str(tmp_path), action)
    assert (scene.read_bytes(), script.read_bytes()) == before


@pytest.mark.parametrize("script", ["res://Hero.cs", "res://Hero.CS", "res://Hero.cs:2"])
def test_direct_scene_ops_rejects_csharp_attachment_before_editor_access(script):
    from python.modules.editing.scene_ops import app

    class Context:
        def port(self, name):
            pytest.fail("C# attachment reached editor port %s" % name)

    with pytest.raises(AppError) as caught:
        app.call("scene_ops", {
            "scene": "res://level.tscn", "expected_revision": 0,
            "operations": [{"op": "attach_script", "node": "Body", "script": script}],
        }, Context())
    assert caught.value.kind == "invalid_input"
    assert caught.value.details["reason"] == "unsupported_language"
    assert "GDScript" in caught.value.hint


def test_direct_scene_ops_keeps_gd_script_attachment_supported():
    from python.modules.editing.scene_ops.domain.core import build_request

    request = build_request({
        "scene": "res://level.tscn", "expected_revision": 0,
        "operations": [{"op": "attach_script", "node": "Body", "script": "res://Hero.gd"}],
    })
    assert request["operations"][0]["script"] == "res://Hero.gd"


@pytest.mark.parametrize("operation", ["move", "sync"])
@pytest.mark.parametrize("old,new", [
    ("res://Player.cs", "res://Player.gd"),
    ("res://Player.gd", "res://Player.cs"),
], ids=["csharp-source", "csharp-destination"])
def test_csharp_file_transfer_rejects_before_content_read_or_wal(
        tmp_path, monkeypatch, operation, old, new):
    from python.modules.editing.file_refactor import app
    from tools.probe import file_refactor_context

    root = tmp_path / "project"
    root.mkdir()
    (root / old.removeprefix("res://")).write_bytes(b"class Player {}\n" if old.endswith(".cs") else b"extends Node\n")
    _, ctx, ports = file_refactor_context(root, tmp_path / "state")
    monkeypatch.setattr(ports["paths_fs"], "read_raw", lambda _path: pytest.fail("read C# project bytes"))
    call = app.prepare if operation == "move" else app.sync
    with pytest.raises(AppError) as caught:
        call({"old_path": old, "new_path": new}, ctx)
    assert caught.value.kind == "invalid_input"
    assert ports["journal"].plan_ids() == []


def test_assistant_rejects_csharp_transfers_before_read_or_wal(tmp_path, monkeypatch):
    # assistant_plan activates native tools even on refusal. Leave the next
    # headless agent the exact module identities it had before this test.
    aliases = ('gd_functions', 'function_card')
    before = {name: sys.modules[name] for name in aliases if name in sys.modules}
    with isolated_activation(), monkeypatch.context() as patch:
        _check_transfer_refusals(tmp_path, patch)
    assert {name: sys.modules[name] for name in aliases if name in sys.modules} == before


def _check_transfer_refusals(tmp_path, monkeypatch):
    from python.runtime.bootstrap import build_agent, default_ports
    from python.substrate.fs.godot_io import GodotFiles

    project = tmp_path / 'project'
    (project / 'Scripts').mkdir(parents=True)
    (project / 'project.godot').write_bytes(b'[application]\nconfig/name="Probe"\n')
    (project / 'Scripts/Hero.cs').write_bytes(b'class Hero {}\r\n')
    (project / 'hero.gd').write_bytes(b'extends Node\nfunc step():\n    pass\n')
    state = tmp_path / 'state'
    ports = default_ports(project, 'cli', state_dir=state)
    agent = build_agent(project, profile='cli', state_dir=state, ports=ports)
    monkeypatch.setattr(GodotFiles, 'read_raw', lambda *_: pytest.fail('read project bytes'))
    monkeypatch.setattr(ports['writer'], 'read_raw', lambda *_: pytest.fail('captured mixed package'))
    source = 'res://Scripts/Hero.cs'
    move = dict(action='move_file', path=source, dest='res://Hero.txt')
    tx = dict(action='transaction', operations=[move])
    scene = dict(action='create_scene', scene='res://Hero.tscn', root=dict(name='Hero', type='Node'), operations=[])
    scene_attach = dict(action='edit_scene', scene='res://Hero.tscn', operations=[
        dict(op='attach_script', node='Hero', script='res://Scripts/Hero.CS')])
    rename = dict(action='rename_symbol', kind='function', old_name='step', new_name='jump')
    actions = [move, tx, dict(action='plan', steps=[move]), dict(action='plan', steps=[scene, tx]),
               scene_attach, dict(action='plan', steps=[scene_attach]),
               dict(action='project_command', command=dict(type='atomic_files', operations=[move])),
                dict(action='project_command', command=dict(type='rename_symbol', kind='function',
                                                            declaration=source+':1', old_name='step', new_name='jump')),
                dict(action='move_file', path='res://hero.gd', dest='res://Other.CS'),
               dict(action='rename_file', old_path=source, new_path='res://Other.cs'),
               dict(action='rename_file', path='res://Scripts/', dest='res://Archive/'),
               dict(rename, declaration=source+':1'),
               dict(rename, declaration='res://hero.gd:2', exclude=[source+':1:2'])]
    requests = [dict(action=a) for a in actions] + [dict(operations=[dict(move_file=dict(path=source, dest='res://Other.cs'))])]
    for args in requests:
        answer = agent.call('assistant_plan', args)
        assert not answer['ok'] and answer['kind'] == 'invalid_input' and 'C#' in answer['message'], (args, answer)
        assert ports['journal'].plan_ids() == []


@pytest.mark.parametrize('action', [
    {'action': 'plan', 'steps': [{'action': 'rename_symbol', 'declaration': 'res://Hero.cs:3'}]},
    {'action': 'plan', 'steps': [{'action': 'rename_symbol', 'declaration': 'res://Hero.cs:²'}]},
    {'action': 'plan', 'steps': [{'action': 'project_command', 'command': {
        'type': 'rename_symbol', 'declaration': 'res://Hero.cs:3'}}]},
])
def test_nested_symbol_locators_are_rejected_by_early_guard(action):
    from python.kernel.csharp_transfer import guard_csharp_action

    with pytest.raises(AppError) as caught:
        guard_csharp_action(action)
    assert caught.value.kind == 'invalid_input'


@pytest.mark.parametrize('operation', ['move', 'sync'])
def test_gd_directory_transfer_uses_one_listing(tmp_path, monkeypatch, operation):
    from python.modules.editing.file_refactor import app
    from tools.probe import file_refactor_context

    root = tmp_path / 'project'
    directory = root / ('Archive' if operation == 'sync' else 'Scripts')
    directory.mkdir(parents=True)
    (directory / 'hero.gd').write_bytes(b'extends Node\n')
    (root / 'ScriptsOther').mkdir()
    (root / 'ScriptsOther' / 'other.cs').write_bytes(b'class Other {}\n')
    _, ctx, ports = file_refactor_context(root, tmp_path / 'state')
    fs = ports['paths_fs']
    original = fs.list_files
    listings = []
    def listed():
        listings.append(True)
        return original()
    monkeypatch.setattr(fs, 'list_files', listed)
    call = app.sync if operation == 'sync' else app.prepare
    call(dict(old_path='res://Scripts', new_path='res://Archive', is_directory=True), ctx)
    assert len(listings) == 1


@pytest.mark.parametrize("synchronize", [False, True], ids=["move", "sync"])
def test_csharp_in_casefolded_directory_is_refused_before_content_read(tmp_path, monkeypatch, synchronize):
    from python.modules.editing.file_refactor import app
    from tools.probe import file_refactor_context

    root = tmp_path / "project"
    (root / "Scripts").mkdir(parents=True)
    (root / "Scripts" / "Player.cs").write_bytes(b"class Player {}\n")
    _, ctx, ports = file_refactor_context(root, tmp_path / "state")
    monkeypatch.setattr(ports["paths_fs"], "list_files", lambda: ["sCrIpTs/Player.cs"])
    monkeypatch.setattr(ports["paths_fs"], "read_raw", lambda _path: pytest.fail("read C# project bytes"))
    call = app.sync if synchronize else app.prepare
    args = {"old_path": "res://Scripts", "new_path": "res://Archive", "is_directory": True}
    with pytest.raises(AppError) as caught:
        call(args, ctx)
    assert caught.value.kind == "invalid_input"
    assert ports["journal"].plan_ids() == []
