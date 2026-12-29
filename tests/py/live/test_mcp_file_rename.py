"""Reference-aware file and directory renames through both MCP servers."""
import json
from time import monotonic

import pytest

from .test_mcp_feedback import call, mcp, ok
from .test_scene_plan_plugins import physical


pytestmark = pytest.mark.needs_live


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed'])
@pytest.mark.parametrize('directory', [False, True], ids=['file', 'directory'])
def test_rename_file_in_mixed_project(mcp, tmp_path, directory):
    client, project = mcp
    client.rpc('initialize', protocolVersion='2025-11-25')
    scripts = project / 'Scripts'
    scripts.mkdir()
    code = project / 'Code'
    code.mkdir()
    (code / 'Hero.cs').write_bytes(b'using Godot;\npublic partial class Hero : Node {}\n')
    (code / 'Hero.cs.uid').write_bytes(b'uid://bc0srd1urk0p9\n')
    (scripts / 'Hero.gd').write_bytes(b'extends Node\n')
    (scripts / 'Hero.gd.uid').write_bytes(b'uid://bc0srd1urk0p7\n')
    (project / 'caller.gd').write_bytes(
        b'extends Node\nconst G = preload("res://Scripts/Hero.gd")\n'
        b'const Rel = preload("./Scripts/Hero.gd")\nconst C = preload("res://Code/Hero.cs")\n')
    caller = code / 'Caller.cs'
    original = ('using Godot;\r\nclass Caller { void Use() { /* Путь */ GD.Load<Script>("res://Scripts/Hero.gd");\n'
                'ResourceLoader.Load<Script>(@"Scripts/Hero.gd");\r\n'
                'GD.Load<Script>("res://Code/Hero.cs"); } }\r\n').encode('utf-8-sig')
    caller.write_bytes(original)
    (project / 'Main.tscn').write_bytes(
        b'[gd_scene format=3]\n\n[ext_resource type="Script" path="res://Scripts/Hero.gd" id="1"]\n'
        b'[ext_resource type="Script" path="res://Code/Hero.cs" id="2"]\n\n'
        b'[node name="Root" type="Node"]\nscript = ExtResource("1")\n\n'
        b'[node name="C" type="Node" parent="."]\nscript = ExtResource("2")\n')
    (project / 'Stats.tres').write_bytes(
        b'[gd_resource type="Resource" format=3]\n[ext_resource type="Script" path="res://Scripts/Hero.gd" id="1"]\n'
        b'[resource]\n')
    before = physical(project)
    for unsupported in [dict(action='rename_file', old_path='res://Code/Hero.cs', new_path='res://Code/Champion.cs'),
                        dict(action='rename_file', old_path='res://Code/Hero.cs', new_path='res://Code/Champion.cs',
                             update_references=False),
                        dict(action='rename_file', old_path='res://Code', new_path='res://Other'),
                        dict(action='move_file', path='res://Code/Hero.cs', dest='res://Scripts/Hero.cs')]:
        started = monotonic()
        denied = call(client, 'assistant_plan', action=unsupported)
        if denied.get('kind') == 'unavailable':
            details = denied.get('details') or {}
            stage = details.get('stage')
            reason = details.get('reason')
            pytest.fail(f"assistant_plan/{unsupported['action']}: unavailable after "
                        f"{monotonic() - started:.3f}s; "
                        f"stage={stage if stage in ('godot_start', 'godot_io') else 'unknown'}, "
                        f"reason={reason if reason in ('timeout', 'disconnected', 'invalid_reply', 'launch', 'missing') else 'unknown'}")
        assert denied['kind'] == 'invalid_input' and 'C#' in denied['message']
        assert 'MSBuild' in denied['message'] and 'класс' in denied['message']
        assert 'partial' in denied['hint'] and 'тип' in denied['hint']
        assert 'result' not in denied and physical(project) == before
        assert not list((tmp_path / 'state').rglob('plan_*.jsonl'))

    old, new = ('Scripts', 'Actors') if directory else ('Scripts/Hero.gd', 'Scripts/Champion.gd')
    action = dict(action='rename_file', old_path='res://' + old, new_path='res://' + new)
    caller.write_bytes(original.replace(b'@"Scripts/Hero.gd"', b'"Scripts/" + name'))
    ambiguous = physical(project)
    denied = call(client, 'assistant_plan', action=action)
    assert denied['kind'] == 'invalid_input' and 'res://Code/Caller.cs' in denied['message'], denied
    assert physical(project) == ambiguous
    assert not list((tmp_path / 'state').rglob('plan_*.jsonl'))
    caller.write_bytes(original)

    target = 'Actors/Hero.gd' if directory else 'Scripts/Champion.gd'
    expected = before.copy()
    for suffix in ('', '.uid'):
        expected[target + suffix] = expected.pop('Scripts/Hero.gd' + suffix)
    for name in ('caller.gd', 'Main.tscn', 'Stats.tres', 'Code/Caller.cs'):
        expected[name] = before[name].replace(b'Scripts/Hero.gd', target.encode())
    expected['caller.gd'] = expected['caller.gd'].replace(b'"./', b'"res://')
    changed = {name for name in before.keys() | expected.keys() if before.get(name) != expected.get(name)}

    def preview():
        plan = ok(client, 'assistant_plan', action=action)
        assert plan['state'] == 'PREPARED' and physical(project) == before
        assert {row['path'] for row in plan['diffs']} == {'res://' + name for name in changed}
        assert dict(path='res://Code/Caller.cs', before=original.decode(),
                    after=expected['Code/Caller.cs'].decode()) in plan['diffs']
        return dict(plan_id=plan['plan_id'], digest=plan['digest'])

    assert ok(client, 'assistant_confirm', **preview(), approved=False)['state'] == 'REJECTED'
    assert physical(project) == before
    stale = preview()
    caller.write_bytes(original + b'// external\n')
    modified = physical(project)
    assert call(client, 'assistant_confirm', **stale, approved=True)['kind'] == 'stale_plan'
    assert physical(project) == modified
    caller.write_bytes(original)
    stale = preview()
    shadow = code / 'Other.cs'
    shadow.write_bytes(b'static class GD { public static void Load<T>(string path) {} }')
    modified = physical(project)
    assert call(client, 'assistant_confirm', **stale, approved=True)['kind'] == 'stale_plan'
    assert physical(project) == modified
    shadow.unlink()
    plan = preview()
    receipt = ok(client, 'assistant_confirm', **plan, approved=True)
    assert receipt['state'] == 'COMMITTED' and physical(project) == expected
    wal = next((tmp_path / 'state').rglob(plan['plan_id'] + '.jsonl'))
    rows = [json.loads(line) for line in wal.read_text('utf-8').splitlines()]
    states = [row['state'] for row in rows]
    assert states.index('PREPARED') < states.index('USER_CONFIRMED') < states.index('EFFECT_INTENT')
    assert any(r['state'] == 'EFFECT_INTENT' and r['target'] == 'res://Code/Caller.cs' for r in rows)
    hits = ok(client, 'search', query='res://Scripts/Hero.gd', only_exts=['cs'], format='full')
    assert not hits['matches']
    rollback = dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    caller.write_bytes(expected['Code/Caller.cs'] + b'// external\n')
    modified = physical(project)
    assert call(client, 'assistant_rollback', **rollback)['kind'] == 'conflict'
    assert physical(project) == modified
    caller.write_bytes(expected['Code/Caller.cs'])
    undo = ok(client, 'assistant_rollback', **rollback)
    assert undo['state'] == 'ROLLED_BACK' and physical(project) == before


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed'])
@pytest.mark.parametrize('directory', [False, True], ids=['script', 'folder'])
def test_closed_csharp_transfer_and_restart(tmp_path, feedback_executable, directory, monkeypatch):
    from .test_scene_plan_plugins import Stdio
    from tests.py.security.test_csharp_transfer import FILE, TRANSFER, populate

    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    monkeypatch.delenv('GODOT_AGENT_MCP_EDITOR_STATE', raising=False)
    project, state = tmp_path / 'project', tmp_path / 'state'
    project.mkdir()
    (project / 'project.godot').write_bytes(b'config_version=5\n')
    populate(project)
    action = TRANSFER if directory else FILE
    before = physical(project)
    expected = {}
    for path, data in before.items():
        if directory or path != 'Scripts/Extra.cs':
            path = path.replace('Scripts/', 'Moved/')
        expected[path] = data.replace(b'Scripts/Hero.cs', b'Moved/Hero.cs')
    client = Stdio(project, state, tmp_path / 'plan.log', feedback_executable)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25')

        def preview():
            plan = ok(client, 'assistant_plan', action=action)
            assert physical(project) == before
            assert {r['path'][6:]: r['after'] for r in plan['diffs']} == {
                p: expected[p].decode() if p in expected else None
                for p in before.keys() | expected.keys() if before.get(p) != expected.get(p)}
            return dict(plan_id=plan['plan_id'], digest=plan['digest'])

        assert ok(client, 'assistant_confirm', **preview(), approved=False)['state'] == 'REJECTED'
        stale = preview()
        rules = project / 'Directory.Build.targets'
        rules.write_bytes(before[rules.name] + b'\n')
        changed = physical(project)
        assert call(client, 'assistant_confirm', **stale, approved=True)['kind'] == 'stale_plan'
        assert physical(project) == changed
        rules.write_bytes(before[rules.name])
        plan = preview()
        entry = ok(client, 'assistant_confirm', **plan, approved=True)['entry_id']
        assert physical(project) == expected
        wal = next(state.rglob(plan['plan_id'] + '.jsonl'))
        rows = [json.loads(line) for line in wal.read_text('utf-8').splitlines()]
        states = [r['state'] for r in rows]
        assert states.index('USER_CONFIRMED') < states.index('EFFECT_INTENT') < states.index('COMMITTED')
        assert [r['op'] for r in rows if r['state'] == 'EFFECT_INTENT' and r['target'].endswith('/Hero.cs')] == [
            'move', 'replace_raw']
    finally:
        client.close()
    client = Stdio(project, state, tmp_path / 'rollback.log', feedback_executable)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25')
        undo = dict(plan_id=plan['plan_id'], entry_id=entry)
        script = project / 'Moved/Hero.cs'
        script.write_bytes(expected['Moved/Hero.cs'] + b'// external\n')
        changed = physical(project)
        assert call(client, 'assistant_rollback', **undo)['kind'] == 'conflict'
        assert physical(project) == changed
        script.write_bytes(expected['Moved/Hero.cs'])
        assert ok(client, 'assistant_rollback', **undo)['state'] == 'ROLLED_BACK'
        assert physical(project) == before and not script.parent.exists()
    finally:
        client.close()
