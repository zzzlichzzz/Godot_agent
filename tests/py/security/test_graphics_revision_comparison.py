"""Comparison reveals only the approved draft and local guards never expand authority."""
import copy
from tests.py.integration.test_graphics_ai import drawing, call
from tests.py.integration.test_graphics_region_readback import flats
from tests.py.integration.test_graphics_region_transfer import operation


def test_foreign_and_absent_scope_cannot_read_before_pixels_or_guarded_edit(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        for command, fields in [('draft_preview', dict(query=dict(x=0, y=0, width=4, height=4, compare_to_revision=2))),
                                ('draft_batch', dict(expected_revision=3, operations=[operation()],
                                                     query=dict(editable_runs=[[1, 1, 1]])))]:
            for context, draft in [(dict(identity, chat_id='foreign'), 'draft_test'), (identity, 'foreign')]:
                answer = agent.call('graphics_ai', dict(command=command, identity=context, draft_id=draft,
                                                        request_id='foreign', **fields))
                assert not answer['ok'] and 'result' not in answer and 'png_b64' not in answer
                assert ports['graphics_drafts'].load('draft_test') == before
    denied = call(agent, identity, 'draft_preview', 'expired', ok=False,
                  query=dict(x=0, y=0, width=4, height=4, compare_to_revision=2))
    assert 'result' not in denied and ports['graphics_drafts'].load('draft_test') == before


def test_guard_diagnostics_are_bounded_row_major_and_the_whole_batch_is_detached():
    from python.kernel.errors import AppError
    from python.modules.graphics.editor.domain.document import new_document
    from python.modules.graphics.editor.domain.workflow import begin, change
    import pytest
    color = [0, 0, 0, 255]
    before = begin(new_document('large_guard', 'Guard', 32, 32), {'a': [color]*3}, 'Bounded', 'none')
    frozen = copy.deepcopy(before)
    with pytest.raises(AppError) as error:
        change(before, [dict(op='rectangle', rect=[0, 0, 8, 8], color=color, filled=True)],
               editable_runs=[[0, 0, 0]])
    assert before == frozen
    assert error.value.details == dict(reason='local_edit_escaped', outside_count=63,
        outside_bounds=[0, 0, 8, 8], outside_sample=[[x, 0] for x in range(1, 8)]+
        [[x, 1] for x in range(8)]+[[0, 2]], sample_truncated=True, atomic=True)
