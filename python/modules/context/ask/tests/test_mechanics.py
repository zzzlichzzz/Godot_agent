"""Exercise action, target and input evidence independently of the bilingual corpus."""
import pytest

from ..domain import evidence, terms


def lookup(query, gd='', cs=''):
    intent = terms.intent(query)
    assert intent, query
    return evidence.describe(intent, 8000, [('actors.gd', gd), ('Guard.cs', 'class Guard {\n' + cs + '\n}')], False)


@pytest.mark.parametrize('query', [
    'health', 'damage', 'weapon armor', 'attack', 'здоровье', 'Jump', 'inventory', 'GrabItem',
    'try_jump', 'file.cs', 'Player.Dash', 'where is TakeDamage called?', 'Где вызывают TryJump?',
    'where is jump defined?', 'res://save inventory.gd', 'jump and dash', 'save or load inventory',
])
def test_identifiers_paths_and_ambiguous_questions_keep_their_route(query):
    assert terms.intent(query) is None


@pytest.mark.parametrize('query,gd,cs,expected', [
    ('прыжок с пола', 'func go():\n    if is_on_floor(): velocity.y = jump_force', '', 'go'),
    ('Как сделать прыжок от стены?', '', 'void WallJump(){ Velocity = Vector3.Up; }', 'WallJump'),
    ('double jump', 'func double_jump(): velocity.y = -100', '', 'double_jump'),
    ('Где лечится герой?', 'func heal(amount): hp += amount', '', 'heal'),
    ('Как добавить предмет в сумку?', '', 'void Insert(Node item) { Bag.Add(item); }', 'Insert'),
    ('pick up an item', 'func collect_item(loot): inventory.append(loot)', '', 'collect_item'),
    ('Where is the inventory saved?', 'func persist(): out.store_var(inventory)', '', 'persist'),
    ('перезарядка оружия', '', 'void ReloadGun(){ Ammo = capacity; }', 'ReloadGun'),
    ('Как отобразить урон?', 'func show_damage(n): label.text = str(n)', '', 'show_damage'),
    ('где обрабатывается ввод для атаки?', '', 'void OnKey(){ if (e.IsActionPressed(action: @"attack")) Hit(); }', 'OnKey'),
    ('How to restore health?', '', 'void RestoreHealth(int delta) { Health += delta; }', 'RestoreHealth'),
    ('как наносится урон?', 'func hit(enemy):\n    print("hit")\n    enemy.take_damage(5)', '', 'hit'),
    ('Как нажать для прыжка?', 'func check():\n    if Input.is_action_pressed(\n        &"jump"):\n        go()', '', 'check'),
    ('Where does the enemy deal damage?', '', 'void Hit(Actor target) => target.TakeDamage(power);', 'Hit'),
])
def test_phrases_and_executable_calls(query, gd, cs, expected):
    text = lookup(query, gd, cs)
    assert ' ' + expected + '\n' in text and ('res://Guard.cs' if cs else 'res://actors.gd') in text, text


@pytest.mark.parametrize('query,gd,cs', [
    ('jump input', 'func read_input():\n    if Input.is_action_pressed("run"): jump()', ''),
    ('dash input', '', 'bool Check() => Input.IsActionPressed(Name("dash"));'),
    ('jump input', '', 'void OnInput(){ if (Input.IsActionPressed("walk")) Jump(); }'),
    ('jump input', 'func read():\n    print(Input.is_action_pressed("jump"))\n    tick()', ''),
    ('where does the character jump?', 'func tick():\n    if Input.is_action_pressed("jump"): pass\n    move_and_slide()', ''),
    ('прыжок с земли', 'func jump():\n    if not is_on_floor(): velocity.y = -300', ''),
    ('прыжок с земли', '', 'void Jump(){ if (!IsOnFloor()) Velocity = Vector3.Up; }'),
    ('прыжок от стены', 'func jump():\n    if not is_on_wall(): velocity.y = -300', ''),
    ('double jump', 'func jump(): print(double_jump)', 'void Jump(double height) { MoveAndSlide(); }'),
    ('jump from wall', 'func jump(): velocity.y = -300\nfunc wall_check(): return is_on_wall()', ''),
    ('take damage', 'func tick(): target.take_damage(3)', 'void DealDamage(Unit u) => u.TakeDamage(2);'),
    ('take damage', 'func display_damage(amount): $Label.text = str(amount)',
     'void TakeDamage(int amount){ System.Console.WriteLine(amount); }'),
    ('где наносится урон?', 'func take_damage(v): health -= v', 'void ShowDamage() => GD.Print("deal");'),
    ('save inventory', 'func save_game(): print(inventory)', 'void StoreInventory() { throw new Exception(); }'),
    ('Where can I craft an item?', 'func add_item(item): inventory.append(item)', ''),
    ('Where does the player dash?', 'func dash_sound(): $Audio.play()', 'void Dash() => audio.Play();'),
    ('Where does the player jump?', 'func play_jump(): anim.play("jump")', 'void Jump() => anim.Play("jump");'),
    ('прыжок с земли', 'func try_jump(): velocity.y = -300', ''),
    ('Where is the jump animation?', 'func jump():\n    velocity.y = -300\n    anim.play("idle")', ''),
])
def test_do_not_weaken_missing_constraints_or_use_unrelated_text(query, gd, cs):
    text = lookup(query, gd, cs)
    assert 'недостаточно данных' in text and 'res://' not in text, text


def test_input_and_implementation_are_separate_and_show_the_supporting_lines():
    code = '''func tick():
    if Input.is_action_pressed(&"dash"): dash()
func dash():
    velocity.x = speed
'''
    control = lookup('dash input', code)
    assert 'actors.gd:1 tick' in control and 'L2: if Input' in control and 'actors.gd:3' not in control
    move = lookup('где реализован рывок?', code)
    assert 'actors.gd:3 dash' in move and 'L4: velocity.x' in move
    assert 'actors.gd:1' not in move or move.index('actors.gd:3') < move.index('actors.gd:1')


def test_corresponding_input_line_is_visible_before_the_snippet_budget_runs_out():
    body = ''.join(f'    if Input.is_action_pressed("{key}"): act()\n' for key in ['up', 'left', 'right', 'dash', 'run'])
    control = lookup('dash input', 'func tick():\n' + body)
    assert 'L5: if Input.is_action_pressed("dash")' in control
    assert '"up"' not in control and '"run"' not in control


def test_computed_input_action_is_reported_as_uncertain():
    script = '''func tick():
    if Input.is_action_pressed(StringName("ju" + "mp")):
        ActionBus.dispatch(&"door")
'''
    answer = lookup('jump input', script)
    assert 'Неопределённое имя InputMap' in answer
    assert 'res://actors.gd:2 (имя действия не определено)' in answer
    assert 'jump input' not in answer


def test_input_action_mentions_in_comments_or_strings_are_not_uncertainty():
    script = '''# Input.is_action_pressed(_computed_action())
func note():
    return "Input.is_action_pressed(_computed_action())"
'''
    answer = lookup('jump input', script)
    assert 'неопределённое имя InputMap' not in answer.lower()
    assert 'недостаточно данных' in answer


def test_unrelated_method_with_input_action_name_is_not_an_input_map_claim():
    answer = lookup('jump input', 'func tick():\n    device.is_action_pressed(action_name)\n')
    assert 'неопределённое имя InputMap' not in answer.lower()
