"""Saved-scene refactors: compare preview, accepted bytes and a native scene load."""
import base64
import json
import os
import subprocess

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, ok, physical


pytestmark = pytest.mark.needs_live
SCENE = 'res://main.tscn'
FILES = {
    'main.tscn': '''[gd_scene format=3]
[ext_resource type="Script" path="res://moved.gd" id="1"]
[ext_resource type="Script" path="res://observer.gd" id="2"]
[ext_resource type="PackedScene" path="res://part.tscn" id="3"]
[node name="Root" type="Node2D"]
[node name="Moved" type="Node2D" parent="."]
position = Vector2(2, 3)
script = ExtResource("1")
peer_path = NodePath("../Observer")
[node name="Tip" type="Node2D" parent="Moved"]
[node name="Observer" type="Node2D" parent="."]
script = ExtResource("2")
peer_path = NodePath("../Moved/Tip")
other_path = NodePath("../Frame/Inner")
[node name="Later" type="Node2D" parent="."]
position = Vector2(10, 20)
[node name="Frame" parent="." instance=ExtResource("3")]
[node name="Extra" type="Node" parent="Frame"]
[node name="Frame2" parent="." instance=ExtResource("3")]
[connection signal="ready" from="Moved/Tip" to="Observer" method="on_ping"]
[connection signal="ready" from="Frame/Inner" to="Observer" method="on_ping"]
[connection signal="ready" from="Frame2/Inner" to="Observer" method="on_ping"]
''',
    'part.tscn': '''[gd_scene format=3]
[node name="Part" type="Node2D"]
[node name="Inner" type="Node2D" parent="."]
''',
    'moved.gd': '''extends Node2D
@export var peer_path: NodePath
func peer():
    return get_node("../Observer")
''',
    'observer.gd': '''extends Node2D
@export var peer_path: NodePath
@export var other_path: NodePath
func tip():
    return $"../Moved/Tip" if has_node(^"../Moved/Tip") else null
func sibling():
    return get_node_or_null(^"../Frame/Inner")
func on_ping():
    pass
''',
    'observer.gd.uid': 'uid://bc0srd1urk0p8\n',
    'unrelated.gd': 'extends Node\n# Frame/Inner\n',
}


def _probe(project, moving):
    script = project.parent / 'probe.gd'
    script.write_bytes(('''extends SceneTree
func _initialize():
    var scene = load("res://main.tscn").instantiate()
    var observer = scene.get_node("Observer")
    var item = scene.get_node("%s")
    var tip = item.get_node("Tip")
    var sibling = scene.get_node("Frame2/Inner")
    var route = Callable(observer, "on_ping")
    var result = [item.peer() == observer, item.get_node(item.peer_path) == observer,
        observer.tip() == tip, observer.get_node(observer.peer_path) == tip,
        item.position.x, item.position.y, item.global_position.x, item.global_position.y,
        tip.is_connected("ready", route), sibling.is_connected("ready", route),
        scene.has_node("Frame"), scene.has_node("Frame/Extra"), observer.sibling() != null]
    if scene.has_node("Frame"):
        result.append(item.get_node(item.inner_path) == scene.get_node("Frame/Inner"))
        result.append(item.inner() == scene.get_node("Frame/Inner"))
    print("NATIVE:", JSON.stringify(result))
    scene.free()
    quit()
''' % ('Later/Moved' if moving else 'Moved')).encode())
    run = subprocess.run([os.environ['GODOT_AGENT_GODOT_BIN'], '--headless', '--path', str(project),
                          '--script', str(script), '--quit-after', '2'], capture_output=True, timeout=60)
    log = (run.stdout + run.stderr).decode('utf-8', 'replace')
    assert run.returncode == 0 and 'ERROR:' not in log and 'WARNING:' not in log, log
    result = json.loads(next(line[7:] for line in log.splitlines() if line.startswith('NATIVE:')))
    expected = [True] * 4 + [2, 3] + ([12, 23] if moving else [2, 3]) + [True, True] + [moving] * 3
    assert result == expected + ([True, True] if moving else [])


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
@pytest.mark.parametrize('scenario', ['move', 'cancel-delete', 'delete'])
def test_subtree_links_and_native_result(mcp, scenario):
    client, project = mcp
    moving = scenario == 'move'
    files = dict(FILES)
    if moving:
        files['main.tscn'] = files['main.tscn'].replace('[node name="Tip"',
            'inner_path = NodePath("../Frame/Inner")\n[node name="Tip"')
        files['moved.gd'] += '@export var inner_path: NodePath\nfunc inner():\n    return get_node(^"../Frame/Inner")\n'
    for name, text in files.items():
        (project / name).write_bytes(text.encode())
    before = physical(project)
    if moving:
        for node, parent in [('Moved', 'Moved/Tip'), ('Moved', 'Frame/Inner'), ('Frame/Inner', 'Later')]:
            failure = call(client, 'node_reparent_preview', path=SCENE, node=node, new_parent=parent)
            assert failure['kind'] == 'invalid_input' and physical(project) == before
        args = dict(node='Moved', new_parent='Later')
        report = ok(client, 'node_reparent_preview', path=SCENE, **args)
        assert report['new_path'] == 'Later/Moved' and report['new_parent'] == 'Later'
        assert set(report['affected_paths']) == {SCENE, 'res://observer.gd', 'res://moved.gd'}
        for item in report['files']:
            if item['path'] != 'res://observer.gd':
                assert b'"../../Frame/Inner"' in base64.b64decode(item['after_bytes'])
    else:
        assert call(client, 'node_delete_preview', path=SCENE, node='.')['kind'] == 'invalid_input'
        args = dict(node='Frame')
        report = ok(client, 'node_delete_preview', path=SCENE, **args)
        assert report['deleted_nodes'] == ['Frame', 'Frame/Extra']
        assert report['affected_paths'] == [SCENE]
        assert [(w['file'], w['line']) for w in report['warnings']] == [(SCENE, 14), ('res://observer.gd', 7)]
        assert all('Frame/Inner' in w['code'] for w in report['warnings'])
        assert any(row[0] == '-' and 'from="Frame/Inner"' in row[-1] for row in report['files'][0]['diff']['lines'])
    expected = {row['path']: base64.b64decode(row['after_bytes'], validate=True) for row in report['files']}
    action = dict(action='reparent_node' if moving else 'delete_node', scene=SCENE, **args)

    def preview():
        plan = ok(client, 'assistant_plan', action=action)
        assert {d['path']: d['after'].encode() for d in plan['diffs']} == expected
        if not moving:
            assert any('Frame/Inner' in message for message in plan['warnings'])
        assert physical(project) == before
        return dict(plan_id=plan['plan_id'], digest=plan['digest'])

    if scenario == 'cancel-delete' or moving:
        rejected = preview()
        assert ok(client, 'assistant_confirm', **rejected, approved=False)['state'] == 'REJECTED'
        assert not call(client, 'assistant_confirm', **rejected, approved=True)['ok']
        assert physical(project) == before
        if not moving:
            return
    scene = project / 'main.tscn'
    stale = preview()
    scene.write_bytes(before['main.tscn'] + b'\n')
    modified = physical(project)
    assert call(client, 'assistant_confirm', **stale, approved=True)['kind'] == 'stale_plan'
    assert physical(project) == modified
    scene.write_bytes(before['main.tscn'])
    plan = preview()
    receipt = ok(client, 'assistant_confirm', **plan, approved=True)
    assert receipt['state'] == 'COMMITTED'
    applied = {**before, **{path[6:]: raw for path, raw in expected.items()}}
    assert physical(project) == applied
    wal = next((project.parent / 'state').rglob(plan['plan_id'] + '.jsonl'))
    journal = wal.read_bytes()
    rows = [json.loads(line) for line in journal.splitlines()]
    assert {r['target'] for r in rows if r['state'] == 'EFFECT_INTENT'} == set(expected)
    assert len([r for r in rows if r['state'] == 'RECEIPT']) == len(expected)
    call(client, 'assistant_confirm', **plan, approved=True)
    assert wal.read_bytes() == journal and physical(project) == applied
    _probe(project, moving)
    undo = dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    scene.write_bytes(applied['main.tscn'] + b'; foreign\n')
    modified = physical(project)
    assert call(client, 'assistant_rollback', **undo)['kind'] == 'conflict'
    assert physical(project) == modified
    scene.write_bytes(applied['main.tscn'])
    assert ok(client, 'assistant_rollback', **undo)['state'] == 'ROLLED_BACK'
    assert physical(project) == before
