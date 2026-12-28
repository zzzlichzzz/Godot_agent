"""Contrast supported GDScript path updates with the C# boundary over MCP."""
import pytest

from .test_mcp_feedback import call, mcp, ok
from .test_scene_plan_plugins import physical


pytestmark = pytest.mark.needs_live


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed'])
def test_rename_file_in_mixed_project(mcp, tmp_path):
    client, project = mcp
    client.rpc('initialize', protocolVersion='2025-11-25')
    scripts = project / 'Scripts'
    scripts.mkdir()
    (scripts / 'Hero.cs').write_bytes(b'using Godot;\npublic partial class Hero : Node {}\n')
    (scripts / 'Hero.cs.uid').write_bytes(b'uid://bc0srd1urk0p9\n')
    (scripts / 'Hero.gd').write_bytes(b'extends Node\n')
    (scripts / 'Hero.gd.uid').write_bytes(b'uid://bc0srd1urk0p7\n')
    (project / 'caller.gd').write_bytes(
        b'extends Node\nconst G = preload("res://Scripts/Hero.gd")\n'
        b'const C = preload("res://Scripts/Hero.cs")\n')
    (project / 'Caller.cs').write_bytes(
        b'using Godot;\nclass Caller { void Use() { GD.Load<Script>("res://Scripts/Hero.gd");\n'
        b'GD.Load<Script>("res://Scripts/Hero.cs"); } }\n')
    (project / 'Main.tscn').write_bytes(
        b'[gd_scene format=3]\n\n[ext_resource type="Script" path="res://Scripts/Hero.gd" id="1"]\n'
        b'[ext_resource type="Script" path="res://Scripts/Hero.cs" id="2"]\n\n'
        b'[node name="Root" type="Node"]\nscript = ExtResource("1")\n\n'
        b'[node name="C" type="Node" parent="."]\nscript = ExtResource("2")\n')
    before = physical(project)

    def rename(ext):
        return dict(action='rename_file', old_path='res://Scripts/Hero.' + ext,
                    new_path='res://Scripts/Champion.' + ext)

    denied = call(client, 'assistant_plan', action=rename('cs'))
    assert denied['kind'] == 'invalid_input' and 'C#' in denied['message']
    assert 'result' not in denied and physical(project) == before
    assert not list((tmp_path / 'state').rglob('plan_*.jsonl'))

    plan = ok(client, 'assistant_plan', action=rename('gd'))
    assert plan['state'] == 'PREPARED' and physical(project) == before
    expected = before.copy()
    for suffix in ('.gd', '.gd.uid'):
        expected['Scripts/Champion' + suffix] = expected.pop('Scripts/Hero' + suffix)
    for name in ('caller.gd', 'Main.tscn'):
        expected[name] = before[name].replace(b'res://Scripts/Hero.gd', b'res://Scripts/Champion.gd')
    changed = {name for name in before.keys() | expected.keys() if before.get(name) != expected.get(name)}
    assert {row['path'] for row in plan['diffs']} == {'res://' + name for name in changed}
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED' and physical(project) == expected
    # Current limitation: the C# literal still names the old GDScript file.
    hits = ok(client, 'search', query='res://Scripts/Hero.gd', only_exts=['cs'], format='full')
    assert [row['path'] for row in hits['matches']] == ['res://Caller.cs']
    undo = ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert undo['state'] == 'ROLLED_BACK' and physical(project) == before
