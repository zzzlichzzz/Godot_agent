"""Integer silhouette adjustments are draft-local, simultaneous and lossless."""
import copy
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import new_document, packed
from python.modules.graphics.editor.domain.raster import composite
from python.modules.graphics.editor.domain.workflow import begin, change, advance, pixels, mask

RED = [200, 30, 50, 255]
GREEN = [30, 180, 70, 255]
ROLES = {'body': [[10, 20, 30, 255], RED, GREEN]}


def paint(x, y, color=RED):
    return dict(op='paint', points=[[x, y]], size=1, color=list(color))


def move(runs=None, dx=1, dy=0):
    return dict(op='silhouette_move', runs=[[1, 1, 2]] if runs is None else runs, dx=dx, dy=dy)


def start(edit=None):
    original = new_document('move_test', 'Synthetic move fixture', 6, 6)
    raw = bytearray(144)
    raw[:4] = bytes([70, 80, 90, 129])
    original['layers'][0]['pixels'] = packed(raw)
    state = begin(original, ROLES, 'Adjust a private silhouette', 'none', edit=edit)
    return change(state, [paint(1, 1), paint(2, 1, GREEN)])


def test_overlap_uses_snapshot_and_preserves_colors_source_and_input():
    state = change(start(), [paint(5, 5)])
    before = copy.deepcopy(state)
    moved = change(state, [move()])
    raw = pixels(moved, 'silhouette')
    assert raw[28:32] == bytes(4)
    assert raw[32:36] == bytes(RED) and raw[36:40] == bytes(GREEN)
    assert mask(moved) == {8, 9, 35}
    assert moved['document']['layers'][0] == before['document']['layers'][0]
    assert state == before and moved['document']['revision'] == before['document']['revision']+1
    assert moved['last_effect']['draft_changed_pixels'] == 3
    assert moved['last_effect']['source_layers_unchanged'] is True
    assert moved['last_effect']['source_erasure_supported'] is False


@pytest.mark.parametrize('dx,dy', [(-1, -1), (0, -1), (1, -1), (-1, 0), (0, 0), (1, 0),
                                  (-1, 1), (0, 1), (1, 1)])
def test_offsets_are_exact_and_reversible_without_resampling(dx, dy):
    state = start()
    moved = change(state, [move(dx=dx, dy=dy)])
    expected = bytearray(144)
    for x, color in [(1, RED), (2, GREEN)]:
        at = ((1+dy)*6+x+dx)*4
        expected[at:at+4] = bytes(color)
    assert pixels(moved, 'silhouette') == expected
    returned = change(moved, [move([[1+dy, 1+dx, 2+dx]], dx=-dx, dy=-dy)])
    assert pixels(returned, 'silhouette') == pixels(state, 'silhouette')
    assert composite(returned['document']) == composite(state['document'])


@pytest.mark.parametrize('op,reason,sample', [
    (move([[1, 1, 3]]), 'silhouette_move_source_empty', [[3, 1]]),
    (move(dx=-2), 'silhouette_move_out_of_bounds', [[1, 1]]),
    (move(dy=-2), 'silhouette_move_out_of_bounds', [[1, 1], [2, 1]]),
])
def test_refusal_identifies_the_bounded_selection_and_never_mutates(op, reason, sample):
    state = start(); before = copy.deepcopy(state)
    with pytest.raises(AppError) as error:
        change(state, [op])
    assert error.value.kind == 'invalid_input'
    assert error.value.details['reason'] == reason and error.value.details['atomic'] is True
    assert error.value.details['affected_sample'] == sample
    assert state == before


def test_unselected_destination_is_not_silently_overwritten_even_with_equal_color():
    state = change(start(), [paint(3, 1, GREEN)])
    before = copy.deepcopy(state)
    with pytest.raises(AppError) as error:
        change(state, [move()])
    assert error.value.details['reason'] == 'silhouette_move_destination_occupied'
    assert error.value.details['affected_sample'] == [[3, 1]]
    assert state == before


def test_source_layer_pixels_are_not_a_movable_selection():
    state = start(); before = copy.deepcopy(state)
    with pytest.raises(AppError) as error:
        change(state, [move([[0, 0, 0]])])
    assert error.value.details['reason'] == 'silhouette_move_source_empty'
    assert state == before


@pytest.mark.parametrize('bad', [
    {}, {'runs': []}, {'runs': [[1, 1, 2]]*257}, {'runs': [[True, 1, 2]]},
    {'runs': [[1, 2, 1]]}, {'runs': [[1, -1, 1]]}, {'runs': [[6, 1, 2]]},
    {'dx': True}, {'dy': 0.5}, {'dx': '1'}, {'dx': 6}, {'dy': -6},
    {'layer': 'layer_1'}, {'copy': True}, {'angle': 45}, {'color': RED},
])
def test_malformed_fields_offsets_and_selection_are_atomic(bad):
    state = start(); before = copy.deepcopy(state)
    operation = dict(move(), **bad) if bad else {'op': 'silhouette_move'}
    with pytest.raises(AppError) as error:
        change(state, [paint(4, 4), operation])
    assert error.value.kind == 'invalid_input' and state == before


@pytest.mark.parametrize('phase', ['flats', 'shading', 'details', 'ready'])
def test_move_is_not_a_later_phase_eraser_or_material_transform(phase):
    state = advance(start())
    if phase != 'flats':
        state = change(state, [dict(op='region', role='body', runs=[[1, 1, 2]])])
        state = advance(state)
        while state['phase'] != phase:
            state = advance(state)
    before = copy.deepcopy(state)
    with pytest.raises(AppError) as error:
        change(state, [move()])
    assert error.value.kind == 'invalid_input' and state == before


@pytest.mark.parametrize('permanent', [False, True])
def test_both_donor_removal_and_destination_changes_obey_existing_masks(permanent):
    edit = dict(editable_runs=[[1, 1, 2]], feedback='Keep all other pixels')
    state = start(edit if permanent else None); before = copy.deepcopy(state)
    kwargs = {} if permanent else dict(editable_runs=[[1, 1, 2]])
    with pytest.raises(AppError) as error:
        change(state, [move()], **kwargs)
    assert error.value.kind == 'denied' and state == before
    assert error.value.details['reason'] == ('protected_pixels_changed' if permanent else 'local_edit_escaped')
    moved = change(state, [move()], editable_runs=[[1, 1, 3]]) if not permanent else None
    if moved is not None:
        assert moved['last_effect']['local_edit']['protected_draft_pixels_unchanged']


def test_return_trip_uses_existing_net_mask_semantics_without_extending_authority():
    state = start(); before = copy.deepcopy(state)
    result = change(state, [move(), move([[1, 2, 3]], dx=-1)], editable_runs=[[5, 5, 5]])
    assert result['last_effect']['visual_changed_pixels'] == result['last_effect']['draft_changed_pixels'] == 0
    assert state == before and pixels(result, 'silhouette') == pixels(before, 'silhouette')


def test_guide_names_canonical_phase_and_private_silhouette_move_only():
    from python.modules.graphics.editor.skill import call
    assert call(dict(command='discover'))['version'] == '1.10.0'
    tools = call(dict(command='load', section='tools'))['content']
    assert 'revision/stage' not in tools
    for phrase in ('"phase":"silhouette"', 'no stage key', 'silhouette_move',
                   'unselected destination', 'not a semantic pose', 'source layers'):
        assert phrase in tools
