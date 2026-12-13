"""ADR-0146: only proved root and override witnesses may reach a detached editor."""
from pathlib import Path

import pytest

from python.kernel.errors import AppError
from python.substrate.engine.overlay_links import check_saved_links, saved_links
from python.substrate.engine.overlay_roots import check_children, placeholder, project_children
from tests.py.security.test_scene_script_isolation import fixture


SOURCE = (b'@tool\nextends Node3D\n@export var speed: float = 3\n@export var enabled := true\n'
          b'@export var count: int\n@export var unrelated := 1:\n\tset(x): unrelated = x\n'
          b'static var marker = FileAccess.open("res://PRIVATE_CANARY", FileAccess.WRITE)\n')
BASE = (b'[gd_scene format=3 uid="uid://base"]\n'
        b'[ext_resource type="Script" path="res://unit.gd" id="s"]\n'
        b'[node name="Unit" type="Node3D"]\nscript = ExtResource("s")\n'
        b'[node name="Interior" type="Marker3D" parent="."]\n')
DERIVED = (b'[gd_scene format=3 uid="uid://derived"]\n'
           b'[ext_resource type="PackedScene" uid="uid://base" path="res://base.tscn" id="b"]\n'
           b'[node name="Derived" unique_id=90 instance=ExtResource("b")]\n')
VALUES = b'speed = 7.5\nenabled = false\ncount = -2\n'
MAIN = (b'[gd_scene format=3]\n'
        b'[ext_resource type="PackedScene" uid="uid://derived" path="res://derived.tscn" id="d"]\n'
        b'[node name="Main" type="Node3D"]\n'
        b'[node name="One" parent="." unique_id=91 instance=ExtResource("d")]\n' + VALUES +
        b'[node name="Two" parent="." unique_id=92 instance=ExtResource("d")]\n')
LOCAL = b'[node name="Local" type="Node3D" parent="." index="1" unique_id=93]\n'
HUD = b'[node name="HUD" type="CanvasLayer" parent="." index="2" unique_id=94]\n'
ADD = dict(op='add_node', parent='.', name='HUD', type='CanvasLayer')
ACTION = dict(action='edit_scene', scene='res://main.tscn', operations=[ADD])


def _setup(tmp_path, *, source=SOURCE, base=BASE, derived=DERIVED, main=MAIN):
    adapter, project, calls = fixture(tmp_path)
    for name, raw in [('unit.gd', source), ('base.tscn', base), ('derived.tscn', derived), ('main.tscn', main)]:
        (project / name).write_bytes(raw)
    return adapter, project, calls


@pytest.mark.parametrize('main', [MAIN, DERIVED + VALUES + LOCAL], ids=['instance', 'inherited-root'])
def test_only_inert_defaults_and_required_layout_reach_godot(tmp_path, main):
    adapter, project, calls = _setup(tmp_path, main=main)
    runner = adapter.runner

    def inspect(argv, **kwargs):
        scratch = Path(argv[argv.index('--path')+1])
        assert (scratch / 'unit.gd').read_bytes() == (
            b'extends Node3D\n@export var count: int = 0\n@export var enabled: bool = true\n'
            b'@export var speed: float = 3.0\n')
        assert (scratch / 'main.tscn').read_bytes() == main
        if main == MAIN:
            assert not (scratch / 'base.tscn').exists()
            root = (scratch / 'derived.tscn').read_bytes()
            assert b'uid="uid://derived"' in root and b'Interior' not in root
        else:
            root = (scratch / 'base.tscn').read_bytes()
            assert b'[node name="Interior" type="Node" parent="."]' in root and b'Marker3D' not in root
        assert b'[node name="Reference" type="Node3D"]' in root
        return runner(argv, **kwargs)

    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'unavailable' and len(calls) == 1
    assert (project / 'unit.gd').read_bytes() == SOURCE and (project / 'main.tscn').read_bytes() == main


@pytest.mark.parametrize('declaration', [
    b'@export var speed := compute()', b'@export var speed := 1.0:\n\tget: return speed',
    b'@export var speed: float:\n\tset(x): speed = x', b'@export var speed: int = 3',
    b'@export var speed: float = 1e999', b'@export_storage var speed := 3.0',
    b'@export var speed: float\n@export var speed := 4.0', b'class Inner:\n\t@export var speed := 3.0',
    b'const float = 5\n@export var speed: float', b'var bait = "@export var speed: float"',
])
def test_unproved_scalar_declaration_refuses_before_engine(tmp_path, declaration):
    adapter, _, calls = _setup(tmp_path, source=SOURCE.replace(b'@export var speed: float = 3', declaration))
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('extra', [
    dict(base=BASE.replace(b'script = ', b'speed = 4.0\nscript = ')),
    dict(derived=DERIVED + b'speed = 4.0\n'), dict(derived=DERIVED + b'script = null\n'),
    dict(main=MAIN + b'speed = 1\n'), dict(main=MAIN + b'speed = 1e999\n'),
    dict(main=MAIN + b'count = 9223372036854775808\n'), dict(main=MAIN + b'count = -9223372036854775809\n'),
    dict(main=MAIN + b'count = 1\ncount = 2\n'), dict(main=MAIN + b'other = NodePath("One")\n'),
    dict(main=MAIN + b'[editable path="One"]\n'),
    dict(main=MAIN + b'[connection signal="ready" from="One" to="." method="_ready"]\n'),
    dict(main=MAIN + b'[node name="Extra" type="Node" parent="One/Interior"]\n'),
    dict(main=DERIVED + VALUES + b'[node name="Interior" parent="." index="0"]\n'),
    dict(main=DERIVED + VALUES + LOCAL + b'visible = false\n'),
    dict(main=DERIVED + VALUES, base=BASE + b'[editable path="Interior"]\n'),
    dict(main=DERIVED + VALUES, base=BASE + b'[node name="Nested" type="Node" parent="Interior"]\n'),
])
def test_unproved_saved_value_or_layout_refuses_before_engine(tmp_path, extra):
    adapter, _, calls = _setup(tmp_path, **extra)
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'denied' and not calls


def test_chain_resolves_relative_base_and_never_guesses_a_script_identity():
    leaf = DERIVED.replace(b'uid://derived', b'uid://leaf').replace(b'uid://base', b'uid://derived').replace(
        b'res://base.tscn', b'derived.tscn')
    files = {'family/leaf.tscn': leaf, 'family/derived.tscn': DERIVED, 'base.tscn': BASE}
    view, uid, script, kind = placeholder('family/leaf.tscn', files, {})
    assert (uid, script, kind) == (b'uid://leaf', 'res://unit.gd', 'Node3D')
    assert b'base' not in view and b'unit.gd' not in view
    files['family/derived.tscn'] += b'script = null\n'
    assert placeholder('family/leaf.tscn', files, {})[2:] == ('', 'Node3D')


@pytest.mark.parametrize('base,derived,kind', [
    (BASE, DERIVED.replace(b'uid://base', b'uid://other'), 'conflict'),
    (BASE, DERIVED.replace(b'res://base.tscn', b'res://missing.tscn'), 'invalid_input'),
    (BASE, DERIVED.replace(b'res://base.tscn', b'res://derived.tscn'), 'invalid_input'),
    (BASE, DERIVED.replace(b'[node', DERIVED.splitlines()[1] + b'\n[node'), 'invalid_input'),
    (BASE.replace(b'type="Node3D"', b'type="Node3D" type="Node"'), DERIVED, 'invalid_input'),
])
def test_no_fallback_node_for_unresolved_base(base, derived, kind):
    with pytest.raises(AppError) as caught:
        placeholder('derived.tscn', {'derived.tscn': derived, 'base.tscn': base}, {})
    assert caught.value.kind == kind


@pytest.mark.parametrize('modified', [
    MAIN.replace(b'7.5', b'7.6'), MAIN.replace(b'-2', b'2'), MAIN.replace(b'false', b'true'),
    MAIN.replace(b'speed = 7.5\n', b''), MAIN.replace(b'speed = 7.5\n', b'') + b'speed = 7.5\n',
    MAIN + b'count = -2\n', MAIN.replace(b'unique_id=91', b'unique_id=93'),
    MAIN + MAIN.splitlines()[-1] + b'\n', MAIN.replace(b'uid://derived', b'uid://other'),
])
def test_scalar_override_loss_move_or_substitution_is_a_conflict(modified):
    links = saved_links(ACTION, MAIN, scalars=True)
    assert len(links) == 1 and len(next(iter(links.values())).nodes) == 2
    check_saved_links(MAIN, links.values(), MAIN)
    with pytest.raises(AppError) as caught:
        check_saved_links(modified, links.values(), MAIN)
    assert caught.value.kind == 'conflict'


@pytest.mark.parametrize('modified', [
    HUD, HUD + LOCAL, LOCAL + HUD.replace(b'index="2"', b'index="0"'),
    LOCAL.replace(b'Node3D', b'Node') + HUD, LOCAL.replace(b'93', b'95') + HUD,
    LOCAL + HUD.replace(b'parent="."', b'parent="Interior"'),
])
def test_inherited_child_structure_is_checked_after_save(modified):
    original = DERIVED + VALUES
    _, layout = project_children(BASE, original + LOCAL, [ADD])
    check_children(original + LOCAL + HUD, layout)
    with pytest.raises(AppError) as caught:
        check_children(original + modified, layout)
    assert caught.value.kind == 'conflict'
