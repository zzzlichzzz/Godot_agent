"""Gameplay descriptions: ground answers in code and distinguish unrelated clips."""
import pytest

from ..domain import evidence, terms


def ask(query, script):
    intent = terms.intent(query)
    assert intent, query
    return evidence.describe(intent, 8000, [('unit.gd', script)], False)


@pytest.mark.parametrize('query,name', [
    ('Почему герой не хватается за выступ?', 'catchEdge'),
    ('Схватиться за край в воздухе', 'latchToLedge'),
    ('Взбирание по стремянке', 'ascendStepladder'),
    ('Как игрок карабкается по лестнице?', 'ladderClimbing'),
    ('Где уничтожается воксель?', 'destroyVoxel'),
    ('Сохранить позу', 'persistPose'),
    ('Удаление блока', 'eraseBlock'),
    ('ladder ascent', 'подъёмПоЛестнице'),
    ('Запись позы', 'записать_позу'),
])
def test_alternative_names_and_inflections(query, name):
    answer = ask(query, f'extends Node\nstatic func {name}():\n    return true\n')
    assert f'res://unit.gd:2 {name}\n  L2: static func {name}():' in answer


@pytest.mark.parametrize('query', [
    'grab_ledge', 'climbLadder', 'climb ladder.gd', 'res://save pose.gd', 'hero',
    'func climb_ladder()', 'лестница и уступ в прыжке', 'ladder grab and climb',
    'climb', 'дверь', 'поза', 'что значит блокировка?', 'climb ladder' + '!' * 512,
])
def test_legacy_references_and_ambiguous_queries_keep_their_route(query):
    assert terms.intent(query) is None


@pytest.mark.parametrize('query,script', [
    ('ladder', 'func climb_from_hang():\n    velocity.y = 1'),
    ('Захват уступа', 'func knowledge_grab():\n    return true'),
    ('Захват уступа', 'func grab_key():\n    # find ledge\n    print("ledge")'),
    ('Захват уступа', 'func grab_ledge(target: Node):\n    pass'),
    ('Захват уступа', 'func grab_ledge():\n    print("TODO")'),
    ('Захват уступа', 'func grab_ledge():\n    print("unterminated'),
    ('Захват уступа', 'func foo():\n    var s = """\nfunc grab_ledge():\n    return true\n"""'),
    ('Захват уступа', 'func grab_key():\n    return key\nfunc ledge():\n    return edge'),
    ('Удалить блок', 'func remove_block_effect():\n    $Shield.hide()'),
    ('Удалить блок', 'func check(block):\n    while true:\n        break'),
    ('Анимация подъёма по лестнице', 'func climb_ladder():\n    velocity.y = 1\n    anim.play("idle")'),
    ('Анимация подъёма по лестнице', 'func go():\n    anim.play("climb_from_hang")\n    anim.play("ladder_idle")'),
    ('Анимация подъёма по лестнице', 'func go():\n    $Audio.play("ladder_climb")'),
    ('подъем по лестнице', 'func go():\n    $AnimationPlayer.play(&"ladder_climb")'),
    ('подъем по лестнице', 'func play_ladder_climb():\n    play("ladder_climb")'),
])
def test_no_unsupported_evidence(query, script):
    assert 'res://' not in ask(query, script)


@pytest.mark.parametrize('query,body', [
    ('Захват уступа', 'var text = input.text.strip_edges()\n    input.grab_focus()'),
    ('Захват уступа', 'if ledge.is_colliding(): button.grab_focus()'),
    ('Захват уступа', 'var grab = input.text.strip_edges()'),
    ('Удалить блок', 'edit.set_block_signals(true)\n    edit.clear()'),
    ('Удалить блок', 'edit.set_block_signals(true)\n    remove_child(edit)'),
    ('Удалить блок', 'clear()\n    var changed_block = text.strip_edges()'),
    ('Удалить блок', 'highlight.clear(); label.text = block'),
    ('Удалить блок', 'var code_block = editor.selection\n    output.clear()'),
])
def test_ui_operations_are_not_gameplay_evidence(query, body):
    assert 'res://' not in ask(query, f'func update():\n    {body}\n')


@pytest.mark.parametrize('query,body', [
    ('Захват уступа', 'button.grab_focus()\n    if $EdgeProbe.is_colliding(): grab()'),
    ('Захват уступа', 'grab_ledge(input.text.strip_edges())'),
    ('Удалить блок', 'edit.set_block_signals(true)\n    blocks.clear()'),
    ('Удалить блок', 'var picked_block = ray.target\n    grid.clear_cell(picked_block.pos)'),
    ('Удалить блок', 'clearBlock(target)'),
])
def test_relevant_action_survives_ui_code_in_the_same_function(query, body):
    answer = ask(query, f'func update():\n    {body}\n')
    assert 'res://unit.gd:1 update' in answer and body.splitlines()[-1].strip() in answer


def test_motion_and_animation_can_share_a_function_without_sharing_proof():
    script = '''func go_up_ladder():
    climb_speed = 3
    velocity.y = climb_speed
    $AnimationPlayer.play(
        &"ladder_climb")
    $AnimationPlayer.queue("idle")
'''
    motion = ask('Подъём по лестнице', script)
    playback = ask('Где анимация подъёма по лестнице?', script)
    assert 'L3: velocity.y' in motion and 'ladder_climb' not in motion
    assert 'L5: &"ladder_climb"' in playback and 'idle' not in playback


def test_prioritize_the_actual_airborne_check_over_a_named_swimming_method():
    script = '''func grab_ledge_in_swim():
    position.y = 3
func tick():
    if not is_on_floor() and $EdgeProbe.is_colliding():
        if Input.is_action_pressed(&"grip"):
            velocity = Vector3.ZERO
'''
    text = ask('Игрок не цепляется за уступ в прыжке', script)
    assert text.index('res://unit.gd:3 tick') < text.index('res://unit.gd:1 grab_ledge_in_swim')
    assert 'L4: if not is_on_floor()' in text and 'L5: if Input.is_action_pressed(&"grip")' in text


def test_deterministic_bounded_evidence_and_partial_data_notice():
    scripts = [(f'file{i}.gd', 'func save_pose():\n    store_pose()') for i in range(10)]
    terms_for_pose = terms.intent('Сохранение поз')
    text = evidence.describe(terms_for_pose, 8000, scripts, True)
    assert text == evidence.describe(terms_for_pose, 8000, reversed(scripts), True)
    assert text.count('res://') == 6 and 'только часть' in text and 'не все' in text
    for budget in (0, 400, 444):
        small = evidence.describe(terms_for_pose, budget, [("huge.gd", None)] + scripts, False)
        assert len(small) <= max(400, budget) and 'только часть' in small and 'не все' in small
        assert 'res://file0.gd:1 save_pose' in small and 'huge.gd' not in small
