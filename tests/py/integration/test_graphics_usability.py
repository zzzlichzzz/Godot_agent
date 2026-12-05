"""Black-box U001 findings become provider-independent executable regressions."""
import copy
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import new_document, packed
from python.modules.graphics.editor.domain.raster import composite
from python.modules.graphics.editor.domain.workflow import begin, change, advance, inspect_stage
from python.modules.graphics.editor.skill import call as guidance
from tests.py.integration.test_graphics_ai import drawing, call, preview, PLAN

COLOR = [20, 60, 200, 255]
EDIT = dict(editable_runs=[[1, 1, 1]], feedback='Fix this eye; preserve everything else.')


def state(source=False):
    doc = new_document('usability', 'Synthetic local correction', 4, 4)
    if source:
        raw = bytearray(64)
        raw[20:24] = bytes(COLOR)
        doc['layers'][0]['pixels'] = packed(raw)
    return begin(doc, PLAN['roles'], PLAN['brief'], 'none', edit=EDIT)


def paint(x=1, y=1, rgba=None):
    return dict(op='paint', points=[[x, y]], size=1, color=rgba or COLOR)


@pytest.mark.parametrize('count', [1, 32])
def test_protected_refusal_has_bounded_coordinates_and_recovery_without_mutation(count):
    doc = new_document('bounded', 'Bounds example', 32, 2)
    original = begin(doc, PLAN['roles'], PLAN['brief'], 'none',
                     edit=dict(EDIT, editable_runs=[[1, 31, 31]]))
    before = copy.deepcopy(original)
    with pytest.raises(AppError) as caught:
        change(original, [dict(op='rectangle', rect=[0, 0, count, 1], color=COLOR, filled=True)])
    error = caught.value
    assert error.kind == 'denied' and error.hint
    assert error.details['reason'] == 'protected_pixels_changed'
    assert error.details['protected_change_count'] == count
    assert error.details['protected_change_bounds'] == [0, 0, count, 1]
    assert error.details['protected_change_sample'] == [[x, 0] for x in range(min(count, 16))]
    assert error.details['sample_truncated'] == (count > 16)
    assert error.details['atomic'] is True
    assert 'narrow' in error.hint.lower() and 'editable_runs' in error.hint
    assert original == before


def test_stale_revision_explains_read_before_retry_and_preserves_private_state(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        created = call(agent, identity, 'draft_create', 'create', plan=dict(PLAN, edit=EDIT))
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        answer = call(agent, identity, 'draft_batch', 'stale', ok=False,
                      expected_revision=99, operations=[paint()])
        assert answer['kind'] == 'stale_plan' and 'draft_read' in answer['hint']
        assert answer['details'] == dict(current_revision=created['revision'],
                                         expected_revision=99, draft_unchanged=True)
        assert ports['graphics_drafts'].load('draft_test') == before


def test_dispatcher_refusal_reports_original_revision_and_recovers_in_same_mask(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        created = call(agent, identity, 'draft_create', 'create', plan=dict(PLAN, edit=EDIT))
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        answer = call(agent, identity, 'draft_batch', 'outside', ok=False,
                      expected_revision=created['revision'], operations=[paint(), paint(0, 0)])
        assert answer['details']['current_revision'] == created['revision']
        assert answer['details']['draft_unchanged'] is True
        assert answer['details']['protected_change_sample'] == [[0, 0]]
        assert ports['graphics_drafts'].load('draft_test') == before
        fixed = call(agent, identity, 'draft_batch', 'narrowed',
                     expected_revision=created['revision'], operations=[paint()])
        assert fixed['edit']['feedback'] == EDIT['feedback']
        assert fixed['edit']['editable_runs'] == EDIT['editable_runs']
        assert fixed['last_effect']['visual_changed_pixels'] == 1


def test_edit_diff_has_exact_detached_before_after_sample_with_a_size_cap():
    doc = new_document('difference', 'Difference example', 32, 2)
    original = begin(doc, PLAN['roles'], PLAN['brief'], 'none',
                     edit=dict(EDIT, editable_runs=[[0, 0, 31]]))
    changed = change(original, [dict(op='rectangle', rect=[0, 0, 32, 1], color=COLOR, filled=True)])
    report = inspect_stage(changed)['edit']
    assert report['changed_pixels'] == 32 and report['changed_bounds'] == [0, 0, 32, 1]
    assert report['changed_sample_truncated'] is True and len(report['changed_sample']) == 16
    assert report['changed_sample'][0] == dict(at=[0, 0], before=[0, 0, 0, 0], after=COLOR)
    report['changed_sample'][0]['after'][0] = 99
    assert inspect_stage(changed)['edit']['changed_sample'][0]['after'] == COLOR


def test_source_clear_reports_zero_effect_without_claiming_original_erasure():
    original = state(source=True)
    result = change(original, [dict(op='clear', rect=[1, 1, 1, 1])])
    report = inspect_stage(result)
    assert composite(result['document']) == composite(original['document'])
    assert result['document']['layers'][:1] == original['document']['layers'][:1]
    assert report['edit']['changed_pixels'] == 0
    assert report['last_effect'] == dict(revision=result['document']['revision'],
        visual_changed_pixels=0, draft_changed_pixels=0, cleared_draft_pixels=0,
        source_layers_unchanged=True, source_erasure_supported=False,
        warnings=['clear_has_no_visible_effect'])


def test_clear_reports_removed_draft_pixels_and_real_visual_effect():
    original = state(source=True)
    painted = change(original, [paint(rgba=[0, 0, 0, 255])])
    cleared = change(painted, [dict(op='clear', rect=[1, 1, 1, 1])])
    report = inspect_stage(cleared)
    assert report['edit']['changed_pixels'] == 0
    assert report['last_effect']['visual_changed_pixels'] == 1
    assert report['last_effect']['draft_changed_pixels'] == 1
    assert report['last_effect']['cleared_draft_pixels'] == 1
    assert report['last_effect']['warnings'] == []


def test_same_color_overlay_is_not_misreported_as_a_visible_change():
    painted = change(state(source=True), [paint()])
    report = inspect_stage(painted)
    assert report['opaque_pixels'] == 1 and report['edit']['changed_pixels'] == 0
    assert report['last_effect']['visual_changed_pixels'] == 0
    assert report['last_effect']['draft_changed_pixels'] == 1
    cleared = inspect_stage(change(painted, [dict(op='clear', rect=[1, 1, 1, 1])]))
    assert cleared['last_effect']['cleared_draft_pixels'] == 1
    assert cleared['last_effect']['warnings'] == ['clear_has_no_visible_effect']


def test_previous_batch_effect_is_not_presented_as_the_new_stage_effect():
    painted = change(state(), [paint()])
    assert 'last_effect' in inspect_stage(painted)
    assert 'last_effect' not in inspect_stage(advance(painted))


def test_shared_onboarding_has_full_json_and_explains_the_local_stage_transition():
    tools = guidance(dict(command='load', section='tools'))['content']
    workflow = guidance(dict(command='load', section='workflow'))['content']
    assert '"op":"paint"' in tools and '"op":"region"' in tools
    assert '"op":"clear"' in tools and 'current_revision' in tools
    assert 'last_effect' in tools and 'clear_has_no_visible_effect' in tools
    assert 'same-color' in workflow and 'silhouette layer becomes hidden' in workflow
    assert 'returned revision' in workflow and 'repeat' in workflow


def test_repeated_clear_counts_removal_events_not_unique_or_net_pixels():
    original = state()
    clear = dict(op='clear', rect=[1, 1, 1, 1])
    result = change(original, [paint(), clear, paint(), clear])
    effect = inspect_stage(result)['last_effect']
    assert effect['cleared_draft_pixels'] == 2
    assert effect['draft_changed_pixels'] == effect['visual_changed_pixels'] == 0
    assert composite(result['document']) == composite(original['document'])
    assert effect['source_erasure_supported'] is False


def test_back_does_not_label_a_restored_batch_effect_as_the_new_revision(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        created = call(agent, identity, 'draft_create', 'create', plan=dict(PLAN, edit=EDIT))
        painted = call(agent, identity, 'draft_batch', 'paint', expected_revision=created['revision'],
                       operations=[paint()])
        assert painted['last_effect']['visual_changed_pixels'] == 1
        preview(agent, identity, 'preview-painted')
        advanced = call(agent, identity, 'draft_advance', 'advance', expected_revision=painted['revision'])
        restored = call(agent, identity, 'draft_back', 'back', expected_revision=advanced['revision'])
        assert restored['revision'] == advanced['revision'] + 1
        assert restored['edit'] == painted['edit'] and 'last_effect' not in restored


def test_rejected_draft_is_terminal_even_while_approval_remains_live(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        created = call(agent, identity, 'draft_create', 'create', plan=dict(PLAN, edit=EDIT))
        rejected = call(agent, identity, 'draft_reject', 'reject')
        assert rejected['status'] == 'rejected'
        assert ports['graphics_ai_authority'].require(identity['chat_id'])['draft_id'] == 'draft_test'
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        for command, request, kwargs in [
            ('draft_read', 'read-rejected', {}),
            ('draft_batch', 'paint-rejected', dict(expected_revision=created['revision'], operations=[paint()])),
            ('draft_create', 'recreate-rejected', dict(plan=dict(PLAN, edit=EDIT))),
        ]:
            answer = call(agent, identity, command, request, ok=False, **kwargs)
            assert answer['kind'] == 'conflict' and 'already complete' in answer['message']
            assert ports['graphics_drafts'].load('draft_test') == before


def test_guidance_distinguishes_recovery_causes_cumulative_clears_and_terminal_reject():
    tools = guidance(dict(command='load', section='tools'))['content']
    assert 'stale_plan with details.current_revision' in tools
    assert 'Working artwork changed after approval' in tools and 'new native approval' in tools
    assert 'cumulative removal events' in tools and 'same coordinate' in tools
    assert 'consent is not draft lifecycle' in tools and 'terminal' in tools
