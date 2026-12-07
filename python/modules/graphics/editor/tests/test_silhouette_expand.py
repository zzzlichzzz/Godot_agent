"""Generic 6x6 additive flats correction, not a pose or source transform."""
import copy
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import new_document, packed
from python.modules.graphics.editor.domain.workflow import begin, change, advance, pixels, layer, mask, inspect_stage

BLUE = [20, 60, 200, 255]
ORANGE = [220, 80, 40, 255]
ROLES = {'a': [BLUE]*3, 'b': [BLUE]*3, 'unused': [ORANGE]*3}


def expand(runs=None, role='a'):
    return dict(op='silhouette_expand', role=role, runs=[[3, 3, 3]] if runs is None else runs)


def start(edit=None):
    source = new_document('expand_test', 'Synthetic expansion fixture', 6, 6)
    raw = bytearray(144); raw[:4] = bytes([60, 70, 80, 129]); raw[140:144] = bytes(BLUE)
    source['layers'][0]['pixels'] = packed(raw)
    state = begin(source, ROLES, 'Add one private silhouette cell in flats', 'none', edit=edit)
    state = change(state, [dict(op='paint', points=[[x, 1]], size=1, color=rgba)
                           for x, rgba in [(1, ORANGE), (2, [30, 170, 60, 255])]])
    state = advance(state)
    return change(state, [dict(op='region', role=role, runs=[[1, x, x]])
                          for role, x in [('a', 1), ('b', 2)]])


def test_expand_preserves_exact_old_pixels_masks_source_layers_and_input():
    state = start(); before = copy.deepcopy(state)
    operations = [expand([[4, 3, 4], [0, 5, 5], [4, 3, 3]])]; original_ops = copy.deepcopy(operations)
    result = change(state, operations)
    selected = {5, 27, 28}
    assert result['regions'] == {'a': [5, 7, 27, 28], 'b': [8]}
    assert mask(result) == {7, 8} | selected and not layer(result, 'silhouette')['visible']
    expected = copy.deepcopy(before['document']); expected['revision'] += 1
    for kind in ('silhouette', 'flats'):
        raw = pixels(before, kind)
        for at in selected: raw[4*at:4*at+4] = bytes(BLUE)
        next(row for row in expected['layers'] if row['id'] == before['layers'][kind])['pixels'] = packed(raw)
    assert result['document'] == expected
    assert state == before and operations == original_ops
    assert result['roles'] == before['roles'] and result['layers'] == before['layers']
    assert result['phase'] == 'flats' and inspect_stage(result)['uncovered_pixels'] == 0
    effect = result['last_effect']
    assert effect['visual_changed_pixels'] == effect['region_changed_pixels'] == 3
    assert effect['draft_changed_pixels'] == 6 and effect['cleared_draft_pixels'] == 0
    assert effect['source_layers_unchanged'] and not effect['source_erasure_supported']


def test_declared_unassigned_role_can_receive_and_256_runs_count_unique_cells():
    state = start(); before = copy.deepcopy(state)
    result = change(state, [expand([[3, 3, 3]]*256, role='unused')])
    assert result['regions'] == dict(before['regions'], unused=[21])
    assert pixels(result, 'silhouette')[84:88] == bytes(ORANGE)
    assert pixels(result, 'flats')[84:88] == bytes(ORANGE)
    assert result['last_effect']['region_changed_pixels'] == result['last_effect']['visual_changed_pixels'] == 1
    assert result['last_effect']['draft_changed_pixels'] == 2 and state == before


@pytest.mark.parametrize('alpha', [1, 129, 255])
def test_any_preexisting_nonzero_alpha_is_occupied_even_for_the_same_role(alpha):
    state = start(); raw = pixels(state, 'silhouette'); raw[31] = alpha
    layer(state, 'silhouette')['pixels'] = packed(raw); before = copy.deepcopy(state)
    with pytest.raises(AppError) as error: change(state, [expand([[1, 1, 1]])])
    assert error.value.details['reason'] == 'silhouette_expand_occupied'
    assert error.value.details['affected_sample'] == [[1, 1]] and state == before


@pytest.mark.parametrize('phase', ['silhouette', 'shading', 'details', 'ready'])
def test_expansion_is_flats_only_not_relocation_or_a_later_phase_transform(phase):
    state = start()
    if phase == 'silhouette': state = begin(new_document('fresh', 'Fresh', 6, 6), ROLES, 'Fresh', 'none')
    else:
        while state['phase'] != phase: state = advance(state)
    before = copy.deepcopy(state)
    with pytest.raises(AppError) as error: change(state, [expand()])
    assert error.value.kind == 'invalid_input' and state == before


@pytest.mark.parametrize('bad', [
    {}, {'runs': None}, {'runs': []}, {'runs': [[3, 3, 3]]*257}, {'runs': [[True, 3, 3]]},
    {'runs': [[3, False, 3]]}, {'runs': [[3, 3, True]]}, {'runs': [[3.0, 3, 3]]},
    {'runs': [[3, 3.0, 3]]}, {'runs': [[3, 3, 3.0]]}, {'runs': [[3, 3, '3']]},
    {'runs': [(3, 3, 3)]}, {'runs': [[3, 3]]}, {'runs': [[3, 3, 3, 0]]},
    {'runs': [[3, 4, 3]]}, {'runs': [[-1, 3, 3]]}, {'runs': [[6, 3, 3]]},
    {'runs': [[3, -1, 3]]}, {'runs': [[3, 3, 6]]}, {'role': None}, {'role': []},
    {'role': {}}, {'role': True}, {'role': 'PRIVATE_ROLE_DO_NOT_ECHO'},
    {'layer': 'layer_1'}, {'path': 'PRIVATE_PATH_DO_NOT_ECHO'}, {'color': BLUE}, {'dx': 1},
])
def test_strict_fields_runs_and_declared_role_reject_the_whole_batch_without_echo(bad):
    state = start(); before = copy.deepcopy(state)
    operation = dict(expand(), **bad) if bad else {'op': 'silhouette_expand'}
    with pytest.raises(AppError) as error: change(state, [expand([[4, 4, 4]]), operation])
    assert error.value.kind == 'invalid_input' and state == before
    assert 'PRIVATE_' not in str(error.value) and 'PRIVATE_' not in str(error.value.details)
