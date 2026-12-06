"""Observed release failure: scripts commit, then Label.position blocks the queue."""
from tests.py.panel_tf.test_model_command_feedback import conversation
from tests.py.panel_tf.test_scripted_scene_workflow import GAME, PLAYER, main_scene
from tests.py.panel_tf.test_task_progression import advance, create
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


def set_property(node, name, kind, value):
    return dict(op='set_node_property', node=node, property=name, value=dict(type=kind, value=value))


def reported_scene():
    # Exact structural stage from the 2026-12-06 manual failure; executable
    # script bodies are minimized to existing nonexecution-canary fixtures.
    return dict(action='create_scene', scene='res://game.tscn',
        root=dict(name='Game', type='Node2D', script='res://level.gd'), operations=[
            dict(op='add_node', parent='.', name='Player', type='CharacterBody2D'),
            dict(op='attach_script', node='Player', script='res://player.gd', replace_existing=False),
            set_property('Player', 'position', 'Vector2', [100, 520]),
            dict(op='add_node', parent='Player', name='Camera2D', type='Camera2D'),
            set_property('Player/Camera2D', 'position', 'Vector2', [0, -40]),
            set_property('Player/Camera2D', 'position_smoothing_enabled', 'bool', True),
            set_property('Player/Camera2D', 'limit_left', 'int', 0),
            set_property('Player/Camera2D', 'limit_right', 'int', 2000),
            set_property('Player/Camera2D', 'limit_top', 'int', -300),
            set_property('Player/Camera2D', 'limit_bottom', 'int', 800),
            dict(op='add_node', parent='.', name='UI', type='CanvasLayer'),
            dict(op='add_node', parent='UI', name='ScoreLabel', type='Label'),
            set_property('UI/ScoreLabel', 'position', 'Vector2', [24, 18]),
            set_property('UI/ScoreLabel', 'text', 'String', 'Монеты: 0 из 0')])


def test_accept_scripts_then_preview_the_reported_label_scene_without_another_send(client, cold_tf6, monkeypatch, tmp_path):
    canary = tmp_path/'ORIGINAL_CODE_EXECUTED'
    monkeypatch.setenv('AGENT_PREVIEW_CANARY', str(canary))
    package = dict(action='plan', steps=[create('level.gd', GAME), create('player.gd', PLAYER),
                                       reported_scene(), main_scene()])
    _, post, sent = conversation(client, cold_tf6, monkeypatch, [package])
    snapshots = [physical(client[1])]; receipts = []
    response = post('/chat', prompt='Создай маленький платформер с интерфейсом счёта.')
    for index, paths in enumerate(({'res://level.gd', 'res://player.gd'}, {'res://game.tscn'}, {'res://project.godot'}), 1):
        assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
        assert response.json['preview']['batch']['index'] == index
        assert {diff['path'] for diff in response.json['preview']['diffs']} == paths
        assert physical(client[1]) == snapshots[-1] and not canary.exists() and len(sent) == 1
        if index == 2:
            after = response.json['preview']['diffs'][0]['after']
            assert 'offset_left = 24.0' in after and 'offset_top = 18.0' in after
            assert 'Монеты: 0 из 0' in after and 'limit_right = 2000' in after
        confirmed = post('/chat/confirm_action', approved=True)
        assert confirmed.status_code == 200 and confirmed.json['state'] == 'COMMITTED', confirmed.json
        receipts.append(confirmed.json); snapshots.append(physical(client[1]))
        response = advance(post, confirmed.json['continuation_request'], str(index))
    assert response.status_code == 200 and response.json['state'] == 'final', response.json
    assert not canary.exists() and len(sent) == 1
    for index, receipt in reversed(list(enumerate(receipts))):
        response = post('/tools/call', name='assistant_rollback',
                        args={key: receipt[key] for key in ('plan_id', 'entry_id')})
        assert response.status_code == 200 and physical(client[1]) == snapshots[index], response.json
