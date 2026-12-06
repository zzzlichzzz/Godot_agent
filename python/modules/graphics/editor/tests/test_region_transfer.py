"""Selected ownership transfer, not full-mask replacement or source erasure."""
import copy
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import new_document
from python.modules.graphics.editor.domain.raster import composite
from python.modules.graphics.editor.domain.workflow import begin, change, advance, inspect_stage

RED, AMBER, GREEN = [220, 50, 50, 255], [240, 150, 30, 255], [30, 170, 70, 255]


def transfer(runs=None, **fields):
    return dict(op='region_transfer', from_role='a', to_role='b', runs=[[1, 1, 1]] if runs is None else runs, **fields)


def assigned(same=False, edit=None):
    colors = (RED, RED if same else AMBER, GREEN)
    roles = {role: [color, color, color] for role, color in zip(('a', 'b', 'c'), colors)}
    state = begin(new_document('transfer', 'Synthetic transfer', 4, 4), roles, 'Local boundary', 'none', edit=edit)
    state = advance(change(state, [dict(op='rectangle', rect=[0, 1, 4, 1], color=RED, filled=True)]))
    return change(state, [dict(op='region', role=role, runs=runs) for role, runs in
        [('a', [[1, 0, 1]]), ('b', [[1, 2, 2]]), ('c', [[1, 3, 3]])]])


@pytest.mark.parametrize('same', [False, True])
def test_one_run_moves_only_selected_ownership_and_reports_net_mask_effect(same):
    state = assigned(same); original = copy.deepcopy(state)
    moved = change(state, [transfer()]); read = inspect_stage(moved, include_region_runs=True)
    assert state == original
    assert read['region_runs'] == {'a': [[1, 0, 0]], 'b': [[1, 1, 2]], 'c': [[1, 3, 3]]}
    assert read['revision'] == original['document']['revision']+1 and read['phase'] == 'flats'
    assert read['uncovered_pixels'] == 0 and read['opaque_pixels'] == 4
    before, after = composite(state['document']), composite(moved['document'])
    assert [p for p in range(16) if before[p*4:p*4+4] != after[p*4:p*4+4]] == ([] if same else [5])
    assert read['last_effect']['region_changed_pixels'] == 1
    assert read['last_effect']['visual_changed_pixels'] == (0 if same else 1)
    assert moved['document']['layers'][0] == original['document']['layers'][0]


def test_whole_donor_transfer_keeps_empty_assigned_role_without_empty_region_operation():
    state = assigned(); moved = change(state, [transfer([[1, 0, 1]])])
    read = inspect_stage(moved, include_region_runs=True)
    assert read['region_runs'] == {'a': [], 'b': [[1, 0, 2]], 'c': [[1, 3, 3]]}
    assert read['regions']['a'] == 0 and read['uncovered_pixels'] == 0
    assert advance(moved)['phase'] == 'shading'
    with pytest.raises(AppError): change(moved, [dict(op='region', role='a', runs=[])])


def test_transfer_there_and_back_in_one_batch_reports_zero_net_mask_changes():
    state = assigned(); reverse = dict(op='region_transfer', from_role='b', to_role='a', runs=[[1, 1, 1]])
    result = change(state, [transfer(), reverse])
    assert result['regions'] == state['regions']
    assert composite(result['document']) == composite(state['document'])
    assert result['last_effect']['region_changed_pixels'] == result['last_effect']['visual_changed_pixels'] == 0


@pytest.mark.parametrize('replacements,expected', [
    ([('b', [[1, 1, 1]]), ('c', [[1, 2, 3]])], 2),
    ([('b', [[1, 2, 2]]), ('a', [[1, 0, 1]])], 0)])
def test_mixed_transfer_and_legacy_replacements_count_whole_batch_net_ownership(replacements, expected):
    state = assigned(); before = copy.deepcopy(state)
    result = change(state, [transfer()]+[dict(op='region', role=role, runs=runs) for role, runs in replacements])
    assert result['last_effect']['region_changed_pixels'] == expected
    assert result['last_effect']['visual_changed_pixels'] == expected
    assert state == before


def test_wrong_owner_sample_is_bounded_and_late_failure_rolls_back_every_operation():
    state = assigned(); before = copy.deepcopy(state)
    with pytest.raises(AppError) as caught:
        change(state, [transfer(), transfer([[1, 3, 3]])])
    error = caught.value
    assert error.kind == 'invalid_input' and error.hint
    assert error.details == dict(reason='region_transfer_source_mismatch', unmatched_count=1,
        unmatched_bounds=[3, 1, 4, 2], unmatched_sample=[[3, 1]], sample_truncated=False, atomic=True)
    assert state == before


def test_source_mismatch_lists_at_most_sixteen_coordinates_in_row_major_order():
    state = begin(new_document('large_transfer', 'Large', 8, 8),
        {'a': [RED]*3, 'b': [AMBER]*3}, 'Bounded mismatch', 'none')
    state = advance(change(state, [dict(op='rectangle', rect=[0, 0, 8, 8], color=RED, filled=True)]))
    state = change(state, [dict(op='region', role='a', runs=[[0, 0, 0]]),
        dict(op='region', role='b', runs=[[0, 1, 7]]+[[y, 0, 7] for y in range(1, 8)])])
    with pytest.raises(AppError) as caught:
        change(state, [transfer([[y, 0, 7] for y in range(8)])])
    details = caught.value.details
    assert details['unmatched_count'] == 63 and details['unmatched_bounds'] == [0, 0, 8, 8]
    assert details['unmatched_sample'] == [[p % 8, p//8] for p in range(1, 17)]
    assert details['sample_truncated'] and details['atomic']


@pytest.mark.parametrize('phase', ['silhouette', 'shading', 'details', 'ready'])
def test_transfer_does_not_change_stage_or_mutate_non_flats(phase):
    if phase == 'silhouette':
        state = begin(new_document('wrong_phase', 'Phase', 4, 4), {'a': [RED]*3, 'b': [AMBER]*3}, 'Phase', 'none')
    else:
        state = assigned()
        while state['phase'] != phase: state = advance(state)
    before = copy.deepcopy(state)
    with pytest.raises(AppError): change(state, [transfer()])
    assert state == before


@pytest.mark.parametrize('replacement', [
    {'from_role': 'missing'}, {'to_role': 'missing'}, {'from_role': True}, {'to_role': []},
    {'to_role': 'a'}, {'runs': []}, {'runs': None}, {'runs': [[1, True, 1]]},
    {'runs': [[4, 0, 0]]}, {'runs': [[1, -1, 0]]}, {'runs': [[1, 2, 1]]},
    {'runs': [[1, 4, 4]]}, {'runs': '1,1,1'}, {'layer': 'layer_1'}, {'color': AMBER}])
def test_malformed_transfer_is_atomic_and_cannot_target_layers_or_expand_canvas(replacement):
    state = assigned(); before = copy.deepcopy(state)
    with pytest.raises(AppError): change(state, [dict(transfer(), **replacement)])
    assert state == before


def test_declared_but_unassigned_recipient_is_not_an_implicit_new_mask():
    state = assigned(); state['roles']['unassigned'] = [GREEN]*3
    with pytest.raises(AppError): change(state, [dict(transfer(), to_role='unassigned')])


def test_protected_rgba_stays_frozen_even_when_transfer_is_semantically_valid():
    edit = dict(editable_runs=[[1, 0, 0]], feedback='Only x0 can change')
    # A same-color overlay outside the mask is allowed only because its net RGBA is unchanged.
    source = new_document('protected_transfer', 'Protected transfer', 4, 4)
    from python.modules.graphics.editor.domain.document import packed
    source['layers'][0]['pixels'] = packed(bytes(16)+bytes(RED)*4+bytes(32))
    roles = {'a': [RED]*3, 'b': [AMBER]*3, 'c': [RED]*3}
    state = begin(source, roles, 'Bounded correction', 'none', edit=edit)
    state = advance(change(state, [dict(op='rectangle', rect=[0, 1, 4, 1], color=RED, filled=True)]))
    state = change(state, [dict(op='region', role='a', runs=[[1, 0, 2]]),
                          dict(op='region', role='c', runs=[[1, 3, 3]])])
    # Seed b at the one editable cell, retaining a at protected x1/x2.
    state = change(state, [dict(op='region', role='a', runs=[[1, 1, 2]]),
                          dict(op='region', role='b', runs=[[1, 0, 0]])])
    before = copy.deepcopy(state)
    with pytest.raises(AppError) as caught: change(state, [transfer()])
    assert caught.value.kind == 'denied' and caught.value.details['reason'] == 'protected_pixels_changed'
    assert state == before
    same = change(state, [dict(transfer(), to_role='c')])
    assert composite(same['document']) == composite(state['document'])
    assert same['last_effect']['region_changed_pixels'] == 1


def test_legacy_overlap_gets_bounded_coordinates_and_a_recovery_hint():
    state = assigned(); before = copy.deepcopy(state)
    with pytest.raises(AppError) as caught:
        change(state, [dict(op='region', role='b', runs=[[1, 1, 2]])])
    assert caught.value.message == 'Named regions must not overlap.'
    assert caught.value.hint and caught.value.details == dict(reason='region_overlap', overlap_count=1,
        overlap_bounds=[1, 1, 2, 2], overlap_sample=[[1, 1]], sample_truncated=False, atomic=True)
    assert state == before


def test_legacy_overlap_lists_at_most_sixteen_coordinates_with_exclusive_bounds():
    state = begin(new_document('large_overlap', 'Large overlap', 8, 8),
        {'a': [RED]*3, 'b': [AMBER]*3}, 'Bounded overlap', 'none')
    state = advance(change(state, [dict(op='rectangle', rect=[0, 0, 8, 8], color=RED, filled=True)]))
    state = change(state, [dict(op='region', role='a', runs=[[y, 0, 7] for y in range(8)])])
    before = copy.deepcopy(state)
    with pytest.raises(AppError) as caught:
        change(state, [dict(op='region', role='b', runs=[[y, 0, 7] for y in range(8)])])
    details = caught.value.details
    assert details['overlap_count'] == 64 and details['overlap_bounds'] == [0, 0, 8, 8]
    assert details['overlap_sample'] == [[p % 8, p//8] for p in range(16)]
    assert details['sample_truncated'] and details['atomic'] and state == before
