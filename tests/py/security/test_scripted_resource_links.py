"""#42: only a separate saved scene link may hide the catalog from the editor."""
from pathlib import Path

import pytest

from python.kernel.errors import AppError
from tests.py.scripted_catalog import ASSEMBLY, CATALOG, CATALOG_REF, UID, WORLD, setup_world
from tests.py.security.test_scene_script_isolation import fixture


ADD = dict(op='add_node', parent='.', type='CanvasLayer', name='Overlay')
ACTION = dict(action='edit_scene', scene='res://assembly.tscn', operations=[ADD])


def _setup(tmp_path):
    adapter, project, calls = fixture(tmp_path)
    setup_world(project)
    return adapter, project, calls


def test_scripted_catalog_and_source_code_stay_out_of_editor(tmp_path):
    adapter, project, calls = _setup(tmp_path)
    runner = adapter.runner

    def inspect(argv, **kwargs):
        scratch = Path(argv[argv.index('--path') + 1])
        assert {p.relative_to(scratch).as_posix() for p in scratch.rglob('*')
                if p.is_file() and '_t1_overlay' not in p.parts} == {
                    'project.godot', 'assembly.tscn', WORLD, 'world.gd'}
        assert (scratch / 'assembly.tscn').read_bytes() == ASSEMBLY
        assert (scratch / 'world.gd').read_bytes() == b'extends Node3D\n@export var radius: int = 8\n'
        root = (scratch / WORLD).read_bytes()
        assert UID.encode() in root and b'type="Node3D"' in root and b'catalog' not in root
        return runner(argv, **kwargs)

    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'unavailable' and len(calls) == 1  # fixture stops at import
    assert (project / 'assembly.tscn').read_bytes() == ASSEMBLY


@pytest.mark.parametrize('case', ['direct', 'world', 'empty', 'inside', 'mixed', 'shared', 'editable', 'inherited'])
def test_required_catalog_refuses_before_editor(tmp_path, case):
    adapter, project, calls = _setup(tmp_path)
    action = ACTION
    if case == 'direct':
        action = dict(action='edit_resource', resource='res://' + CATALOG, operations=[])
    elif case == 'world':
        action = dict(ACTION, scene='res://' + WORLD)
    elif case == 'empty':
        action = dict(ACTION, operations=[])
    elif case == 'inside':
        action = dict(ACTION, operations=[ADD, dict(ADD, parent='World')])
    elif case == 'mixed':
        action = dict(ACTION, operations=[ADD, dict(op='set_node_property', node='.', property='visible',
                                                   value=dict(type='bool', value=False))])
    elif case == 'shared':
        (project / 'assembly.tscn').write_bytes(ASSEMBLY.replace(b'[node name="Assembly"', CATALOG_REF +
            b'[node name="Assembly"').replace(b'[node name="World"', b'metadata/catalog = ExtResource("c")\n'
                                             b'[node name="World"'))
    elif case == 'editable':
        (project / 'assembly.tscn').write_bytes(ASSEMBLY + b'[editable path="World"]\n')
    else:
        (project / 'assembly.tscn').write_bytes(ASSEMBLY.replace(b'[node name="Assembly" type="Node3D"]\n', b'')
                                               .replace(b' parent="."', b''))
    with pytest.raises(AppError) as caught:
        adapter.prepare(action)
    assert caught.value.kind == 'denied' and not calls
    assert caught.value.details == dict(isolation_reason='scripted_resource', source='res://' + CATALOG, line=1)


@pytest.mark.parametrize('case,kind', [('uid', 'conflict'), ('type', 'denied'), ('default', 'denied'),
                                      ('getter', 'denied'), ('missing', 'invalid_input')])
def test_uncertain_link_or_field_cannot_reach_editor(tmp_path, case, kind):
    adapter, project, calls = _setup(tmp_path)
    if case == 'uid':
        (project / 'assembly.tscn').write_bytes(ASSEMBLY.replace(UID.encode(), b'uid://wrong'))
    elif case == 'type':
        (project / 'assembly.tscn').write_bytes(ASSEMBLY.replace(b'12\n', b'12.0\n'))
    elif case == 'default':
        (project / WORLD).write_bytes((project / WORLD).read_bytes() + b'radius = 10\n')
    elif case == 'getter':
        (project / 'world.gd').write_bytes(b'extends Node3D\n@export var radius: int:\n\tget: return 8\n')
    else:
        (project / 'catalog.gd').unlink()
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == kind and not calls


def test_catalog_change_during_prepare_invalidates_the_snapshot(tmp_path, monkeypatch):
    adapter, project, calls = _setup(tmp_path)
    catalog = project / CATALOG
    changed = catalog.read_bytes() + b'; edited concurrently\n'

    def concurrent_edit(action, snapshot, scratch, isolated):
        assert CATALOG in snapshot.before and CATALOG not in snapshot.inputs
        catalog.write_bytes(changed)
        return {}, scratch / 'response.json'

    monkeypatch.setattr(adapter, '_execute', concurrent_edit)
    with pytest.raises(AppError) as caught:
        adapter.prepare(ACTION)
    assert caught.value.kind == 'conflict' and not calls and not adapter.last_dependencies
    assert catalog.read_bytes() == changed and (project / 'assembly.tscn').read_bytes() == ASSEMBLY


@pytest.mark.parametrize('new', [b'', b'radius = 12.0\n', b'radius = 13\n'])
def test_serialized_scalar_must_match_before_diff(tmp_path, new):
    adapter, _, calls = _setup(tmp_path)
    snapshot = adapter._prepare_inputs(ACTION, 'assembly.tscn')
    assert snapshot.before.keys() >= {WORLD, 'world.gd', CATALOG, 'catalog.gd'}
    before = ASSEMBLY + b'[node name="Overlay" type="CanvasLayer" parent="."]\n'
    with pytest.raises(AppError) as caught:
        adapter._restore(ACTION, 'assembly.tscn', snapshot, before.replace(b'radius = 12\n', new), {}, {}, {})
    assert caught.value.kind == 'conflict' and not calls
