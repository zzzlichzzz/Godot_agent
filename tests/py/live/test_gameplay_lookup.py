"""The six reports, through a running MCP server and real Godot project reads."""
import os

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, ok
from tests.py.live.test_scene_plan_plugins import physical

pytestmark = pytest.mark.needs_live

SCRIPTS = {
    'actor.gd': '''extends CharacterBody3D
func try_grab_ledge(is_jumping: bool, ledge: RayCast3D) -> bool:
    return is_jumping and ledge.is_colliding()
func climb_ladder():
    velocity.y = 3
    move_and_slide()
''',
    'film.gd': '''# Подъём из виса. Игрок начинает анимацию после прыжка.
extends AnimationPlayer
func play_climb_from_hang():
    play("climb_from_hang")
func play_ledge_grab():
    play("ledge_grab")
func play_ladder_climb():
    play("ladder_climb")
''',
    'grid.gd': '''# Удалить блок
extends Node
func remove_block(grid: Dictionary, block_id: int):
    grid.erase(block_id)
''',
    'saved.gd': '''# Сохранение поз
extends Node
func save_poses(out: FileAccess, poses: Array):
    out.store_var(poses)
''',
}
CASES = [
    ('Захват уступа', 'actor.gd:2', 'try_grab_ledge'),
    ('Подъём по лестнице', 'actor.gd:4', 'climb_ladder'),
    ('Анимация подъёма по лестнице', 'film.gd:7', 'play_ladder_climb'),
    ('Игрок не цепляется за уступ в прыжке', 'actor.gd:2', 'try_grab_ledge'),
    ('Удалить блок', 'grid.gd:3', 'remove_block'),
    ('Сохранение поз', 'saved.gd:3', 'save_poses'),
]


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_mixed_gameplay_and_exact_csharp_context(mcp):
    client, root = mcp
    guide = client.rpc('initialize', protocolVersion='2025-11-25', capabilities={},
                       clientInfo={'name': 'mixed', 'version': '1'})['instructions']
    script = '''public partial class Motor : CharacterBody3D {
    bool TryGrabLedge(bool jumping) => jumping && ray.IsColliding();
    void ClimbLadder() => MoveAndSlide();
    void Show() => animation.Play("ladder_climb");
    void RemoveBlock() => tiles.Erase(id);
    void SavePoses() => file.StoreVar(poses);
    void Other() => GD.Print("TryGrabLedge() ");
}'''
    (root / 'Motor.cs').write_bytes(script.replace('\n', '\r\n').encode('utf-8-sig'))
    (root / 'play.gd').write_text('func step(actor):\n    return actor.TryGrabLedge(true)\n')
    before = physical(root)
    for (query, _, _), (n, symbol) in zip(CASES, [(2, 'TryGrabLedge'), (3, 'ClimbLadder'), (4, 'Show'),
                                                  (2, 'TryGrabLedge'), (5, 'RemoveBlock'), (6, 'SavePoses')], strict=True):
        answer = ok(client, 'ask', query=query, budget_chars=400)
        assert f'res://Motor.cs:{n} {symbol}' in answer and f'L{n}: {script.splitlines()[n-1].strip()}' in answer
        assert len(answer) <= 400 and 'Other' not in answer
        if n == 2:
            assert answer.index('Motor.cs:2') < answer.index('play.gd:1')
    card = ok(client, 'ask', query='Motor.TryGrabLedge')
    assert 'Motor.cs:2' in card and 'play.gd:2' in card and 'Motor.cs:7' not in card
    assert 'ClimbLadder' in ok(client, 'ask', query='res://Motor.cs')
    assert call(client, 'ask', query='res://addons/other/Motor.cs')['kind'] == 'denied'
    assert physical(root) == before and 'GDScript and C# gameplay' in guide


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_reported_gameplay_queries_and_live_changes(mcp):
    client, root = mcp
    client.rpc('initialize', protocolVersion='2025-11-25', capabilities={}, clientInfo={'name': 'probe', 'version': '1'})
    for name, text in SCRIPTS.items():
        (root / name).write_bytes(text.replace('\n', '\r\n').encode('utf-8-sig'))
    for folder in ('.godot', '.agent_history', 'addons/other'):
        (root / folder).mkdir(parents=True, exist_ok=True)
        (root / folder / 'hidden.gd').write_bytes(SCRIPTS['actor.gd'].encode())
    before = physical(root)
    for query, location, name in CASES:
        answer = ok(client, 'ask', query=query, budget_chars=400)
        assert len(answer) <= 400 and f'res://{location} {name}' in answer, answer
        assert 'play_climb_from_hang' not in answer and 'hidden.gd' not in answer
        assert ok(client, 'ask', query=query) == answer
    assert 'play_climb_from_hang' in ok(client, 'ask', query='play_climb_from_hang')
    assert not ok(client, 'search', query='Захват уступа', format='full')['matches']
    assert call(client, 'ask', query='res://addons/other/hidden.gd')['kind'] == 'denied'
    assert physical(root) == before

    actor = root / 'actor.gd'
    stamp = actor.stat()
    actor.write_bytes(actor.read_bytes().replace(b'climb_ladder', b'climb_bridge'))
    os.utime(actor, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert actor.stat().st_size == stamp.st_size
    answer = ok(client, 'ask', query='Подъем по лестнице')
    assert 'только анимация' in answer.lower() and 'res://' not in answer
    assert 'play_ladder_climb' in ok(client, 'ask', query=CASES[2][0])
    (root / 'film.gd').unlink()
    assert 'res://' not in ok(client, 'ask', query='Анимация подъёма по лестнице')
    new = root / 'new.gd'
    new.write_bytes(b'func go():\n    $AnimationPlayer.play("ladder_ascent")\n')
    assert 'res://new.gd:1 go' in ok(client, 'ask', query=CASES[2][0])
    new.rename(root / 'moved.gd')
    assert 'res://moved.gd:1 go' in ok(client, 'ask', query=CASES[2][0])


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_gameplay_candidates_ignore_ui_before_and_after_game_code(mcp):
    client, root = mcp
    client.rpc('initialize', protocolVersion='2025-11-25', capabilities={}, clientInfo={'name': 'probe', 'version': '1'})
    (root / 'menu.gd').write_text('''extends Control
func submit(field):
    var question = field.text.strip_edges()
    field.grab_focus()
func reset(field):
    field.set_block_signals(true)
    field.clear()
func highlight(block: String, output):
    output.clear()
    output.text = block.strip_edges()
''', encoding='utf-8')
    for state in ('absent', 'added', 'removed'):
        for name, text in SCRIPTS.items():
            if state == 'added':
                (root / name).write_text(text, encoding='utf-8')
            elif state == 'removed':
                (root / name).unlink()
        before = physical(root)
        for query, location, name in CASES:
            answer = ok(client, 'ask', query=query)
            paths = [line for line in answer.splitlines() if line.startswith('res://')]
            assert paths == ([f'res://{location} {name}'] if state == 'added' else []), (state, query, answer)
            if state != 'added':
                assert 'недостаточно' in answer
        assert physical(root) == before
