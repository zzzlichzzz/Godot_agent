"""editing.scene_ops: inspect the open editor tree independently of bridge receipts."""
import json
import time

import pytest

from python.kernel.errors import AppError
from python.substrate.editor.client import EditorClient
from tests.py.live import test_editor_branch_live as live
from tests.py.live.test_editor_branch_live import modular_editor_project


pytestmark = pytest.mark.needs_live

# Injected only into the temporary editor plugin. No extra production verbs.
PROBE = '''
var _seen := ""
func _process(_delta: float) -> void:
    if not FileAccess.file_exists("user://action"): return
    var request := FileAccess.get_file_as_string("user://action")
    var root := EditorInterface.get_edited_scene_root()
    if root == null or request == _seen or request == "": return
    _seen = request
    var manager := get_undo_redo()
    var body := root.get_node("Body") as Node2D
    var history := manager.get_history_undo_redo(manager.get_object_history_id(root))
    match request.get_slice(":", 0):
        "edit":
            manager.create_action("Inspector edit", UndoRedo.MERGE_DISABLE, root)
            manager.add_do_property(body, "rotation", body.rotation + 1)
            manager.add_undo_property(body, "rotation", body.rotation)
            manager.commit_action()
        "switch":
            EditorInterface.open_scene_from_path("res://second.tscn" if root.name == &"Probe" else "res://zz_editor_branch_probe.tscn")
        "undo": history.undo()
        "redo": history.redo()
    var added := root.get_node_or_null("Added")
    print("HISTORY ", request, " ", JSON.stringify({
        "root": root.name, "position": [body.position.x, body.position.y],
        "rotation": body.rotation, "visible": body.visible, "version": history.get_version(),
        "added": null if added == null else [added.visible, added.owner == root,
            added.is_connected("ready", Callable(body, "show"))]}))
'''.replace('    ', '\t')


@pytest.fixture
def editor(modular_editor_project):
    binary = live._binary()
    if binary is None:
        pytest.skip('real Godot editor required')
    live.SCENE_FILE.write_bytes(live.SCENE_TEXT.encode())
    (live.PROJECT / 'second.tscn').write_bytes(live.SCENE_TEXT.replace('Probe', 'Second').encode())
    with (live.PROJECT / 'addons/godot_agent/plugin.gd').open('a', encoding='utf-8', newline='\n') as f:
        f.write(PROBE)
    proc, lines, log = live._start_editor(binary, live.SCENE_RES)
    sequence = 0

    def command(action='read'):
        nonlocal sequence
        sequence += 1
        label = f'{action}:{sequence}'
        prefix = f'HISTORY {label} '
        path = live._user_data() / 'action'
        path.write_bytes(label.encode())
        deadline = time.monotonic() + live.SCENE_TIMEOUT
        while time.monotonic() < deadline and proc.poll() is None:
            for line in reversed(log):
                if line.startswith(prefix):
                    return json.loads(line[len(prefix):])
            time.sleep(.05)
        pytest.fail(str(log[-18:]))

    client = None
    try:
        live._wait_port(live._port_file(), lines, log)
        client = EditorClient(port_file=str(live._port_file()))
        assert live._wait_scene(client)['active_scene'] == live.SCENE_RES
        yield client, command
        assert live.SCENE_FILE.read_bytes() == live.SCENE_TEXT.encode()
        assert not any('SCRIPT ERROR:' in line for line in log), log[-25:]
    finally:
        if client:
            client.close()
        live._stop(proc)


def active(client):
    return next(row for row in client.call('editor_state')['open_scenes'] if row['active'])


@pytest.mark.parametrize('event', ['edit', 'switch', 'undo'])
def test_stale_approval_never_changes_the_edited_tree(editor, event):
    client, command = editor
    if event == 'edit':
        command('edit')  # The scene is already dirty before this plan.
    revision = active(client)['revision']
    ops = [live._set('Body', 'visible', False)]
    plan = live._scene_ops(client, revision, ops)
    if event == 'undo':
        command('edit')  # History will be back at the same version before apply.
    command(event)
    if event == 'switch':
        # Deliberately no bridge read while the other scene is active.
        for name in ('Second', 'Probe'):
            deadline = time.monotonic() + live.SCENE_TIMEOUT
            while command()['root'] != name:
                assert time.monotonic() < deadline
            if name == 'Second':
                command('switch')
    before = command()
    with pytest.raises(AppError) as conflict:
        live._scene_ops(client, revision, ops, apply=True, plan_digest=plan['plan_digest'])
    assert conflict.value.kind in ('conflict', 'stale_plan')
    assert command() == before and before['visible']
    current = active(client)
    assert current['revision'] > revision and current['dirty'] == (event == 'edit')
    if event == 'edit':
        assert before['rotation'] == pytest.approx(2) and current['unsaved_changes'] > 0


def test_one_native_undo_and_redo_restore_actual_nodes_properties_and_connections(editor):
    client, command = editor
    initial = command()
    revision = active(client)['revision']
    ops = [dict(op='add_node', parent='.', name='Added', type='Node2D'),
           live._set('Added', 'visible', False), live._set('Body', 'position', dict(x=7, y=8)),
           {'op': 'connect_signal', 'from': 'Added', 'to': 'Body', 'signal': 'ready', 'method': 'show'}]
    plan = live._scene_ops(client, revision, ops)
    assert command() == initial
    with pytest.raises(AppError) as changed_ops:
        client.call('editor_scene_apply', dict(scene=live.SCENE_RES, expected_revision=revision,
            operations=ops[:-1], plan_digest=plan['plan_digest']))
    assert changed_ops.value.kind == 'stale_plan' and command() == initial
    applied = live._scene_ops(client, revision, ops, apply=True, plan_digest=plan['plan_digest'])
    changed = command()
    assert changed == dict(initial, position=[7, 8], added=[False, True, True], version=initial['version'] + 1)
    assert len(applied['receipts']) == len(ops) and applied['applied_revision'] == revision + 1
    assert active(client)['dirty']
    # The new child exists only in memory, so planning from disk would fail here.
    edit = [live._set('Added', 'visible', True)]
    pending = live._scene_ops(client, revision + 1, edit)
    assert command('undo') == initial
    undone = active(client)
    assert undone['revision'] == revision + 2 and not undone['dirty']
    assert command('redo') == changed
    redone = active(client)
    assert redone['revision'] == revision + 3 and redone['dirty']
    with pytest.raises(AppError) as stale:
        live._scene_ops(client, revision + 1, edit, apply=True, plan_digest=pending['plan_digest'])
    assert stale.value.kind == 'conflict' and command() == changed
    for invalid in (live._set('Body', 'position', {'x': 42}), ops[-1]):
        with pytest.raises(AppError) as failed:
            live._scene_ops(client, redone['revision'], edit + [invalid])
        assert failed.value.kind == 'invalid_input' and command() == changed
