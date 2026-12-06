"""One-batch guards constrain net private pixels AND ownership, not just appearance."""
import copy
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import new_document
from python.modules.graphics.editor.domain.workflow import begin, change, advance
from .test_revision_comparison import flats, transfer, TEAL


def test_guard_keeps_the_exact_selected_run_and_reports_its_limited_effect():
    before = flats(); frozen = copy.deepcopy(before)
    after = change(before, [transfer('c')], editable_runs=[[12, 10, 11]])
    assert before == frozen
    assert after['last_effect']['local_edit'] == dict(editable_pixels=2, protected_pixels=1022,
        protected_pixels_unchanged=True, protected_draft_pixels_unchanged=True, protected_ownership_unchanged=True)


@pytest.mark.parametrize('target', ['b', 'c'])
def test_guard_refuses_outside_ownership_even_for_identical_rgba_atomically(target):
    before = flats(); frozen = copy.deepcopy(before)
    with pytest.raises(AppError) as error:
        change(before, [transfer(target)], editable_runs=[[12, 10, 10]])
    assert before == frozen and error.value.kind == 'denied'
    assert error.value.details == dict(reason='local_edit_escaped', outside_count=1,
        outside_bounds=[11, 12, 12, 13], outside_sample=[[11, 12]], sample_truncated=False, atomic=True)


def test_guard_checks_hidden_draft_layers_even_when_composite_is_unchanged():
    state = begin(new_document('hidden_test', 'Hidden', 4, 4), {'a': [TEAL]*3}, 'Local', 'none')
    state = change(state, [dict(op='rectangle', rect=[0, 0, 4, 4], color=TEAL, filled=True)])
    state = advance(state)
    state = change(state, [dict(op='region', role='a', runs=[[y, 0, 3] for y in range(4)])])
    state = advance(advance(state))
    operation = dict(op='paint', points=[[3, 3]], color=TEAL, size=1)
    frozen = copy.deepcopy(state)
    with pytest.raises(AppError) as error:
        change(state, [operation], editable_runs=[[0, 0, 0]])
    assert error.value.details['outside_sample'] == [[3, 3]]
    assert state == frozen
    accepted = change(state, [operation], editable_runs=[[3, 3, 3]])
    assert accepted['last_effect']['visual_changed_pixels'] == 0
    assert accepted['last_effect']['draft_changed_pixels'] == 1
    assert accepted['last_effect']['local_edit']['editable_pixels'] == 1
    assert accepted['last_effect']['local_edit']['protected_pixels'] == 15
    assert 'local_edit' not in change(state, [operation])['last_effect']


def test_guard_is_net_batch_scope_not_a_rule_against_detached_intermediate_work():
    before = flats()
    after = change(before, [transfer('b'), dict(op='region_transfer', from_role='b', to_role='a',
                                               runs=[[12, 10, 11]])], editable_runs=[[0, 0, 0]])
    assert after['regions'] == before['regions'] and after['last_effect']['region_changed_pixels'] == 0
    assert 'local_edit' in after['last_effect']
    assert 'local_edit' not in change(before, [transfer()])['last_effect']


@pytest.mark.parametrize('runs', [[], True, [[0, 0, 32]], [[True, 0, 0]], [[0, 2, 1]], [[0, 0, 0]]*257])
def test_guard_rejects_malformed_or_unbounded_runs(runs):
    with pytest.raises(AppError):
        change(flats(), [transfer()], editable_runs=runs)


def test_guard_does_not_relax_the_drafts_permanent_approved_baseline_mask():
    state = begin(new_document('bounded_test', 'Bounded', 4, 4), {'a': [TEAL]*3}, 'Local', 'none',
                  edit=dict(editable_runs=[[1, 1, 1]], feedback='Keep all other pixels.'))
    with pytest.raises(AppError) as error:
        change(state, [dict(op='paint', points=[[2, 2]], color=TEAL, size=1)], editable_runs=[[2, 2, 2]])
    assert error.value.details['reason'] == 'protected_pixels_changed'
