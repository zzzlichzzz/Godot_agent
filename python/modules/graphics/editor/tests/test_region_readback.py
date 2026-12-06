"""Exact role geometry, not color inference; opt-in readback is detached and bounded."""
import copy
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import new_document
from python.modules.graphics.editor.domain.workflow import begin, change, advance, inspect_stage
from python.modules.graphics.editor.domain.raster import composite

COLOR = [210, 70, 40, 255]
ROLES = {name: [COLOR, COLOR, COLOR] for name in ('a', 'b')}


def assigned(width=4, height=4):
    state = begin(new_document('readback', 'Readback', width, height), ROLES, 'Synthetic role masks', 'none')
    state = advance(change(state, [dict(op='rectangle', rect=[0, 0, width, 2], color=COLOR, filled=True)]))
    return change(state, [dict(op='region', role='b', runs=[[1, 0, 1], [0, 3, 3]]),
                          dict(op='region', role='a', runs=[[1, 3, 3], [0, 1, 2], [1, 2, 2], [0, 0, 1]])])


def exact(state):
    return inspect_stage(state, include_region_runs=True)


def test_canonical_same_color_role_runs_are_exact_sorted_and_not_inferred_from_rgba():
    state = assigned()
    original = copy.deepcopy(state)
    read = exact(state)
    assert read['region_runs'] == {'a': [[0, 0, 2], [1, 2, 3]], 'b': [[0, 3, 3], [1, 0, 1]]}
    assert read['region_runs_revision'] == read['revision'] == state['document']['revision']
    assert read['regions'] == {'a': 5, 'b': 3} and state == original
    # Two equal colors cannot reveal the role boundary in a preview.
    assert composite(state['document'])[:32] == bytes(COLOR) * 8


def test_default_and_false_do_not_disclose_runs_and_opt_in_has_no_mutable_alias():
    state = assigned()
    original = copy.deepcopy(state)
    assert inspect_stage(state) == inspect_stage(state, include_region_runs=False)
    assert 'region_runs' not in inspect_stage(state)
    assert 'region_runs_revision' not in inspect_stage(state)
    read = exact(state)
    read['region_runs']['a'][0][1] = 99
    read['region_runs']['b'].append([3, 0, 3])
    assert state == original and exact(state)['region_runs']['a'][0] == [0, 0, 2]


@pytest.mark.parametrize('phase', ['silhouette', 'flats', 'shading', 'details', 'ready'])
def test_readback_reports_current_revision_at_each_stage_without_advancing(phase):
    state = begin(new_document('empty_readback', 'Readback', 4, 4), ROLES, 'Small masks', 'none')
    if phase != 'silhouette':
        state = assigned()
        while state['phase'] != phase:
            state = advance(state)
    original = copy.deepcopy(state)
    read = exact(state)
    assert read['region_runs_revision'] == state['document']['revision']
    assert read['region_runs'] == ({} if phase == 'silhouette' else {'a': [[0, 0, 2], [1, 2, 3]], 'b': [[0, 3, 3], [1, 0, 1]]})
    assert state == original


def test_maximum_canvas_checker_roles_have_at_most_one_run_per_occupied_pixel():
    state = begin(new_document('max_readback', 'Readback', 64, 64), ROLES, 'Bounded checker roles', 'none')
    state = advance(change(state, [dict(op='rectangle', rect=[0, 0, 64, 64], color=COLOR, filled=True)]))
    expected = {name: [[y, x, x] for y in range(64) for x in range(64) if (x+y) % 2 == n]
                for n, name in enumerate(('a', 'b'))}
    state = change(state, [dict(op='region', role=name, runs=runs) for name, runs in expected.items()])
    read = exact(state)
    assert read['region_runs'] == expected
    assert sum(map(len, read['region_runs'].values())) == 4096


def test_existing_transfer_preserves_other_role_and_failing_late_operation_is_atomic():
    state = assigned()
    original = copy.deepcopy(state)
    # Donor shrink is valid, but receiver then escapes the silhouette: no partial commit.
    with pytest.raises(AppError):
        change(state, [dict(op='region', role='a', runs=[[0, 0, 1], [1, 2, 3]]),
                       dict(op='region', role='b', runs=[[2, 0, 3]])])
    assert state == original
    moved = change(state, [dict(op='region', role='a', runs=[[0, 0, 1], [1, 2, 3]]),
                           dict(op='region', role='b', runs=[[0, 2, 3], [1, 0, 1]])])
    assert moved['regions']['a'] == [0, 1, 6, 7]
    assert moved['regions']['b'] == [2, 3, 4, 5]
    assert state == original
