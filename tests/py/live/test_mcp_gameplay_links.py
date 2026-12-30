"""Follow a call across languages and a consented script move, including its UID."""
from contextlib import contextmanager

import pytest

from tests.py.security.test_csharp_transfer import FILE, decision
from .dotnet_installed_rename import _game
from .test_mcp_feedback import Stdio, call, ok, physical


def create_game(project):
    _game(project)
    hero = project / 'Scripts/Hero.cs'
    methods = (b'    public int Boost(int a) => a + 1;\r\n'
               b'    public int Boost(int a, int b) => a + b;\r\n')
    hero.write_bytes(hero.read_bytes().replace(b'    public Hero()', methods + b'    public Hero()'))
    caller = project / 'caller.gd'
    caller.write_bytes(caller.read_bytes() + b'''func _ready():
    print("BOOST=", $Child.Boost(7), "/", $Child.Boost(1, 2))
    print("UID_PATH=", ResourceUID.get_id_path(ResourceUID.text_to_id("uid://bc0srd1urk0p9")))
''')
    scene = project / 'Main.tscn'
    scene.write_bytes(scene.read_bytes().replace(b'Caller.cs', b'caller.gd').replace(
        b'type="Script" path="res://Scripts', b'type="Script" uid="uid://bc0srd1urk0p9" path="res://Scripts'))


def check_links(client, folder):
    script = f'res://{folder}/Hero.cs'
    request = dict(kind='function', old_name='Boost')
    methods = ok(client, 'functions', path=script, names=['Boost'], format='full')['functions']
    assert len(methods) == 2
    assert call(client, 'usages', declaration_path=script, **request)['kind'] == 'invalid_input'
    for method, line, column in zip(methods, (3, 4), (28, 50)):
        uses = ok(client, 'usages', declaration=f'{script}:{line}:16', function_context=True, **request)
        assert uses['function_context']['body'] == method['snippet']
        assert [(u['path'], u['line'], u['column'], u['confidence']) for u in uses['usages']] == [
            (script, line, 16, 'proven'), ('res://caller.gd', 4, column, 'probable')]
    graph = ok(client, 'scene_deps', path='res://Main.tscn', graph=True)['graph']
    assert graph['complete'] and not graph['stops']
    assert [(e['source'], e['line'], e['kind'], e['target'], e['status']) for e in graph['edges']] == [
        ('res://Main.tscn', 2, 'script', 'res://caller.gd', 'followed'),
        ('res://caller.gd', 2, 'preload', script, 'followed'),
        (script, 6, 'GD.Load', script, 'cycle'), ('res://Main.tscn', 3, 'script', script, 'shared')]
    assert not ok(client, 'verify', path=script)['checked']


@contextmanager
def moved_game(base, monkeypatch, executable):
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(base / 'config'))
    for name in ('GODOT_AGENT_MCP_EDITOR_STATE', 'GODOT_AGENT_MCP_DIAGNOSTICS'):
        monkeypatch.delenv(name, raising=False)
    project = base / 'project'
    create_game(project)
    before = physical(project)
    expected = {p.replace('Scripts/Hero.cs', 'Moved/Hero.cs'): raw.replace(b'Scripts/Hero.cs', b'Moved/Hero.cs')
                for p, raw in before.items()}
    client = Stdio(project, base / 'state', base / 'first.log', executable)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25')
        check_links(client, 'Scripts')
        plan = ok(client, 'assistant_plan', action=FILE)
        assert physical(project) == before
        assert ok(client, 'assistant_confirm', **decision(plan, False))['state'] == 'REJECTED'
        assert physical(project) == before
        plan = ok(client, 'assistant_plan', action=FILE)
        diffs = {p: expected[p].decode() if p in expected else None
                 for p in before.keys() | expected.keys() if before.get(p) != expected.get(p)}
        assert len(plan['diffs']) == len(diffs)
        assert {row['path'][6:]: row['after'] for row in plan['diffs']} == diffs and physical(project) == before
        applied = ok(client, 'assistant_confirm', **decision(plan))
        check_links(client, 'Moved')
        assert physical(project) == expected
    finally:
        client.close()
    try:
        yield project
    finally:
        client = Stdio(project, base / 'state', base / 'restart.log', executable)
        try:
            client.rpc('initialize', protocolVersion='2025-11-25')
            uid = project / 'Moved/Hero.cs.uid'
            undo = dict(plan_id=plan['plan_id'], entry_id=applied['entry_id'])
            assert physical(project) == expected
            uid.write_bytes(b'uid://bc0srd1urk0p7\n')
            changed = physical(project)
            assert call(client, 'assistant_rollback', **undo)['kind'] == 'conflict' and physical(project) == changed
            uid.write_bytes(before['Scripts/Hero.cs.uid'])
            assert ok(client, 'assistant_rollback', **undo)['state'] == 'ROLLED_BACK'
            check_links(client, 'Scripts')
            assert physical(project) == before
        finally:
            client.close()


@pytest.mark.needs_live
@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_overloads_and_scene_after_moving_script_and_uid(tmp_path, monkeypatch, feedback_executable):
    with moved_game(tmp_path, monkeypatch, feedback_executable) as project:
        assert (project / 'Moved/Hero.cs.uid').read_bytes() == b'uid://bc0srd1urk0p9\n'
