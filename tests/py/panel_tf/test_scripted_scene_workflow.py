"""Real Godot + HTTP consent: scripts, scene, main scene, conflicts and rollback."""
import pytest

from tests.py.panel_tf.test_model_command_feedback import conversation
from tests.py.panel_tf.test_task_progression import advance, create
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


GAME = ('extends Node2D\n@export var lives: int = 3\n'
        'var canary = FileAccess.open(OS.get_environment("AGENT_PREVIEW_CANARY"), FileAccess.WRITE)\n'
        'func _on_player_finished():\n\tpass\n')
PLAYER = ('extends CharacterBody2D\n@export var speed: float = 320.0\nsignal finished\n'
          'func _ready():\n\tFileAccess.open(OS.get_environment("AGENT_PREVIEW_CANARY"), FileAccess.WRITE)\n')


def scene():
    return dict(action='create_scene', scene='res://game.tscn',
        root=dict(name='Game', type='Node2D', script='res://game.gd'), operations=[
            dict(op='add_node', parent='.', name='Player', type='CharacterBody2D'),
            dict(op='attach_script', node='Player', script='res://player.gd'),
            dict(op='set_node_property', node='Player', property='speed', value=dict(type='float', value=450.0)),
            dict(op='connect_signal', source='Player', signal='finished', target='.', method='_on_player_finished')])


def main_scene():
    return dict(action='edit_project_settings', operations=[dict(op='set_main_scene', scene='res://game.tscn')])


def test_scripts_scene_main_scene_real_engine_and_exact_rollback(client, cold_tf6, monkeypatch, tmp_path):
    canary = tmp_path/'SOURCE_WAS_EXECUTED'
    monkeypatch.setenv('AGENT_PREVIEW_CANARY', str(canary))
    batch = dict(action='transaction', operations=[create('game.gd', GAME), create('player.gd', PLAYER)])
    _, post, sent = conversation(client, cold_tf6, monkeypatch, [batch, scene(), main_scene(), 'Готово.'])
    original = physical(client[1]); snapshots = [original]; committed = []
    response = post('/chat', prompt='Создай два скрипта, сцену с ними и назначь её главной.')
    for number, expected in enumerate(({'res://game.gd', 'res://player.gd'}, {'res://game.tscn'}, {'res://project.godot'}), 1):
        assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
        assert physical(client[1]) == snapshots[-1] and not canary.exists()
        assert {item['path'] for item in response.json['preview']['diffs']} == expected
        if number > 1:
            assert 'без исполнения' in ' '.join(response.json['preview']['warnings'])
        confirmed = post('/chat/confirm_action', approved=True)
        assert confirmed.status_code == 200 and confirmed.json['state'] == 'COMMITTED', confirmed.json
        committed.append(confirmed.json); snapshots.append(physical(client[1]))
        response = advance(post, confirmed.json['continuation_request'], str(number))
    assert response.status_code == 200 and response.json['state'] == 'final', response.json
    saved = (client[1]/'game.tscn').read_text('utf-8')
    assert 'res://game.gd' in saved and 'res://player.gd' in saved and 'speed = 450.0' in saved
    assert '[connection signal="finished"' in saved and 'method="_on_player_finished"' in saved
    assert all('uid=' not in line for line in saved.splitlines() if 'type="Script"' in line)
    assert 'run/main_scene="res://game.tscn"' in (client[1]/'project.godot').read_text('utf-8')
    assert (client[1]/'game.gd').read_bytes() == GAME.encode() and (client[1]/'player.gd').read_bytes() == PLAYER.encode()
    assert not canary.exists() and len(sent) == 4
    for index in range(len(committed)-1, -1, -1):
        receipt = committed[index]
        response = post('/tools/call', name='assistant_rollback', args=dict(plan_id=receipt['plan_id'], entry_id=receipt['entry_id']))
        assert response.status_code == 200 and response.json['result']['state'] == 'ROLLED_BACK', response.json
        assert physical(client[1]) == snapshots[index]


@pytest.mark.parametrize('changed', ['game.gd', 'player.gd', 'project.godot'])
def test_script_dependency_changed_after_preview_refuses_without_effect(client, cold_tf6, monkeypatch, changed):
    project = client[1]
    (project/'game.gd').write_text(GAME, encoding='utf-8')
    (project/'player.gd').write_text(PLAYER, encoding='utf-8')
    _, post, _ = conversation(client, cold_tf6, monkeypatch, [scene()])
    before = physical(project); response = post('/chat', prompt='Создай сцену со скриптами.')
    assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
    assert physical(project) == before
    path = project/changed; path.write_bytes(path.read_bytes()+b'\n# foreign edit\n')
    changed_bytes = physical(project)
    response = post('/chat/confirm_action', approved=True)
    assert response.status_code == 409 and response.json['kind'] == 'stale_plan', response.json
    assert physical(project) == changed_bytes and not (project/'game.tscn').exists()


def test_edit_scripted_scene_preserves_exports_and_rejects_without_effect(client, cold_tf6, monkeypatch):
    project = client[1]
    (project/'game.gd').write_text(GAME, encoding='utf-8')
    (project/'player.gd').write_text(PLAYER, encoding='utf-8')
    edit = dict(action='edit_scene', scene='res://game.tscn', operations=[
        dict(op='set_node_property', node='.', property='position', value=dict(type='Vector2', value=[20, 30]))])
    _, post, _ = conversation(client, cold_tf6, monkeypatch, [scene(), edit])
    assert post('/chat', prompt='Создай сцену.').json['pending_confirmation']
    confirmed = post('/chat/confirm_action', approved=True)
    assert confirmed.status_code == 200, confirmed.json
    saved = physical(project)
    response = advance(post, confirmed.json['continuation_request'])
    assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
    assert physical(project) == saved
    after = response.json['preview']['diffs'][0]['after']
    assert 'speed = 450.0' in after and '[connection signal="finished"' in after
    assert 'position = Vector2(20, 30)' in after
    response = post('/chat/confirm_action', approved=False)
    assert response.status_code == 200 and response.json['state'] == 'REJECTED', response.json
    assert physical(project) == saved
