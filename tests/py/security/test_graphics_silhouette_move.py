"""The new pixel primitive has no authority, source-layer or IO escape."""
import copy
import json
import pytest
from tests.py.integration.test_graphics_ai import drawing, call
from tests.py.integration.test_graphics_silhouette_move import seeded, MOVE


def test_silhouette_move_requires_the_existing_exact_scope_and_context(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        seeded(agent, identity)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        for context, draft in [(dict(identity, chat_id='foreign'), 'draft_test'), (identity, 'foreign-draft')]:
            error = agent.call('graphics_ai', dict(command='draft_batch', identity=context, draft_id=draft,
                request_id='foreign-move', expected_revision=1, operations=[MOVE]))
            assert not error['ok'] and 'result' not in error
            assert ports['graphics_drafts'].load('draft_test') == before
            assert ports['graphics_store'].load(identity['document_id']) == working
    error = call(agent, identity, 'draft_batch', 'outside-scope', expected_revision=1, operations=[MOVE], ok=False)
    assert 'result' not in error and ports['graphics_drafts'].load('draft_test') == before


def test_unknown_move_fields_are_inert_not_echoed_and_cannot_target_source_or_files(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        seeded(agent, identity)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        for number, extra in enumerate([
            {'layer': 'PRIVATE_VALUE_DO_NOT_ECHO'}, {'path': 'PRIVATE_VALUE_DO_NOT_ECHO'},
            {'url': 'PRIVATE_VALUE_DO_NOT_ECHO'}, {'command': 'PRIVATE_VALUE_DO_NOT_ECHO'},
            {'target': {'PRIVATE_VALUE_DO_NOT_ECHO': True}},
        ]):
            error = call(agent, identity, 'draft_batch', 'extra-'+str(number), expected_revision=1,
                         operations=[dict(MOVE, **extra)], ok=False)
            assert error['kind'] == 'invalid_input' and 'PRIVATE_VALUE' not in json.dumps(error)
            assert ports['graphics_drafts'].load('draft_test') == before
        assert sorted(p.name for p in (tmp_path/'project').iterdir()) == ['project.godot']


def test_destination_and_donor_are_both_subject_to_the_local_net_guard(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        seeded(agent, identity)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        for number, runs in enumerate([[[1, 1, 2]], [[2, 1, 2]]]):
            error = call(agent, identity, 'draft_batch', 'escaped-'+str(number), expected_revision=1,
                         operations=[MOVE], query=dict(editable_runs=runs), ok=False)
            assert error['kind'] == 'denied' and error['details']['reason'] == 'local_edit_escaped'
            assert error['details']['draft_unchanged'] and error['details']['current_revision'] == 1
            assert ports['graphics_drafts'].load('draft_test') == before
        changed = call(agent, identity, 'draft_batch', 'bounded', expected_revision=1,
                       operations=[MOVE], query=dict(editable_runs=[[1, 1, 2], [2, 1, 2]]))
        assert changed['last_effect']['local_edit']['protected_draft_pixels_unchanged']



@pytest.mark.parametrize('reason', ['source_empty', 'out_of_bounds', 'destination_occupied'])
def test_move_refusal_diagnostics_are_bounded_exact_and_row_major(reason):
    from python.kernel.errors import AppError
    from python.modules.graphics.editor.domain.document import new_document
    from python.modules.graphics.editor.domain.workflow import begin, change
    from python.modules.graphics.editor.tests.test_silhouette_move import ROLES
    state = begin(new_document('bounds_test', 'Bounded diagnostic fixture', 32, 2), ROLES, 'Bounded move', 'none')
    if reason != 'source_empty':
        operations = [dict(op='rectangle', rect=[0, 0, 32, 1], color=[1, 2, 3, 255], filled=True)]
        if reason == 'destination_occupied':
            operations.append(dict(op='rectangle', rect=[0, 1, 32, 1], color=[1, 2, 3, 255], filled=True))
        state = change(state, operations)
    before = copy.deepcopy(state)
    operation = dict(op='silhouette_move', runs=[[0, 0, 31]], dx=0, dy=-1 if reason == 'out_of_bounds' else 1)
    with pytest.raises(AppError) as error:
        change(state, [operation])
    y = 1 if reason == 'destination_occupied' else 0
    assert error.value.kind == 'invalid_input'
    assert error.value.details == dict(reason='silhouette_move_'+reason, affected_count=32,
        affected_bounds=[0, y, 32, y+1], affected_sample=[[x, y] for x in range(16)],
        sample_truncated=True, atomic=True)
    assert state == before


@pytest.mark.parametrize('x,y,dx,dy', [(5, 1, 1, 0), (1, 5, 0, 1)])
def test_move_right_and_bottom_escape_late_in_batch_is_atomic(x, y, dx, dy):
    from python.kernel.errors import AppError
    from python.modules.graphics.editor.domain.workflow import change
    from python.modules.graphics.editor.tests.test_silhouette_move import start, paint
    state = change(start(), [paint(x, y)]); before = copy.deepcopy(state)
    with pytest.raises(AppError) as error:
        change(state, [paint(4, 4), dict(op='silhouette_move', runs=[[y, x, x]], dx=dx, dy=dy)])
    assert error.value.kind == 'invalid_input'
    assert error.value.details == dict(reason='silhouette_move_out_of_bounds', affected_count=1,
        affected_bounds=[x, y, x+1, y+1], affected_sample=[[x, y]], sample_truncated=False, atomic=True)
    assert state == before
