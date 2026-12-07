"""User-valued pixels are a frozen contract, not a model's promise."""
import copy
from hashlib import sha256
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import new_document, packed
from python.modules.graphics.editor.domain.raster import composite
from python.modules.graphics.editor.domain.workflow import begin, change, advance, inspect_stage

ROLES = {'body': [[8, 20, 60, 255], [20, 60, 200, 255], [120, 180, 255, 255]]}
EDIT = dict(editable_runs=[[1, 1, 2]], feedback='Improve the small face; keep the body and shoes exact.')


def source():
    doc = new_document('edit_test', 'Synthetic existing art', 4, 4)
    raw = bytearray(64)
    raw[24:28] = bytes(ROLES['body'][1])
    raw[40:44] = bytes([220, 30, 40, 255])
    doc['layers'][0]['pixels'] = packed(raw)
    return doc


def start(edit=None):
    return begin(source(), ROLES, 'A bounded correction', 'top_left', edit=copy.deepcopy(EDIT if edit is None else edit))


def paint(x, y):
    return dict(op='paint', points=[[x, y]], size=1, color=[0, 0, 0, 255])


def test_edit_contract_is_reported_with_exact_baseline_and_frozen_feedback():
    contract = copy.deepcopy(EDIT)
    state = start(contract)
    contract['editable_runs'][0][1] = 0
    contract['feedback'] = 'Changed after creation'
    report = inspect_stage(state)['edit']
    assert report == dict(EDIT, baseline_rgba_sha256=sha256(composite(source())).hexdigest(),
                          editable_pixels=2, protected_pixels=14, changed_pixels=0,
                          changed_bounds=None, changed_sample=[], changed_sample_truncated=False,
                          protected_pixels_unchanged=True)
    assert state['document']['layers'][0] == source()['layers'][0]


def test_outside_change_refuses_whole_batch_without_mutating_earlier_operations():
    state = start()
    before = copy.deepcopy(state)
    with pytest.raises(AppError) as error:
        change(state, [paint(1, 1), paint(2, 2)])
    assert error.value.kind == 'denied'
    assert state == before
    changed = change(state, [paint(1, 1)])
    report = inspect_stage(changed)['edit']
    assert report['changed_pixels'] == 1 and report['changed_bounds'] == [1, 1, 2, 2]
    assert report['protected_pixels_unchanged'] is True


@pytest.mark.parametrize('operation', [
    dict(op='rectangle', rect=[0, 0, 4, 4], filled=True, color=[0, 0, 0, 255]),
    dict(op='ellipse', rect=[0, 0, 4, 4], filled=True, color=[0, 0, 0, 255]),
    dict(op='fill', at=[1, 1], color=[0, 0, 0, 255]),
    dict(op='paint', points=[[1, 1]], size=3, color=[0, 0, 0, 255]),
])
def test_full_tool_footprint_not_only_brush_origin_is_constrained(operation):
    state = start()
    before = copy.deepcopy(state)
    with pytest.raises(AppError) as error:
        change(state, [operation])
    assert error.value.kind == 'denied'
    assert state == before


def test_constraints_survive_every_stage_with_exact_composite_outside_mask():
    original = source()
    state = change(start(), [paint(1, 1), paint(2, 1)])
    state = advance(state)
    state = change(state, [dict(op='region', role='body', runs=[[1, 1, 2]])])
    state = advance(state)
    state = change(state, [dict(op='shade', role='body', tone='light', runs=[[1, 1, 1]])])
    state = advance(state)
    state = change(state, [dict(op='paint', points=[[2, 1]], size=1, color=ROLES['body'][0])])
    state = advance(state)
    assert state['phase'] == 'ready'
    expected = bytearray(composite(original))
    expected[20:24] = bytes(ROLES['body'][2])
    expected[24:28] = bytes(ROLES['body'][0])
    assert composite(state['document']) == bytes(expected)
    assert state['document']['layers'][0] == original['layers'][0]
    report = inspect_stage(state)['edit']
    assert report['editable_runs'] == [[1, 1, 2]] and report['feedback'] == EDIT['feedback']
    assert report['changed_pixels'] == 2 and report['protected_pixels'] == 14


@pytest.mark.parametrize('edit', [
    {}, dict(EDIT, extra=True), dict(EDIT, feedback=''), dict(EDIT, feedback='x'*2049),
    dict(EDIT, editable_runs=[]), dict(EDIT, editable_runs=[[1, -1, 2]]),
    dict(EDIT, editable_runs=[[1, 1, 4]]), dict(EDIT, editable_runs=[[True, 1, 2]]),
    dict(EDIT, editable_runs=[[1, 2, 1]]), dict(EDIT, editable_runs=[[1, 1, 2]]*257),
])
def test_invalid_contract_is_refused_without_mutating_input(edit):
    doc = source()
    before = copy.deepcopy(doc)
    with pytest.raises(AppError):
        begin(doc, ROLES, 'x', 'front', edit=edit)
    assert doc == before


def test_legacy_drawing_plan_is_unchanged():
    state = begin(source(), ROLES, 'Legacy plan', 'front')
    assert 'edit' not in state and 'edit' not in inspect_stage(state)
    assert inspect_stage(change(state, [paint(0, 0)]))['opaque_pixels'] == 1


def test_multilayer_translucent_baseline_is_exact_and_original_layers_stay_unchanged():
    original = source()
    bottom = bytearray(64)
    bottom[:4] = bytes([180, 40, 20, 128])
    original['layers'][0].update(pixels=packed(bottom), opacity=173)
    top = copy.deepcopy(original['layers'][0])
    top['id'] = 'translucent_top'
    top['opacity'] = 119
    raw = bytearray(64)
    raw[:4] = bytes([20, 80, 220, 96])
    raw[40:44] = bytes([30, 170, 60, 64])
    top['pixels'] = packed(raw)
    original['layers'].append(top)
    before = copy.deepcopy(original)
    baseline = composite(original)
    assert 0 < baseline[3] < 255 and 0 < baseline[43] < 255
    state = begin(original, ROLES, 'Keep translucent layers', 'front', edit=EDIT)
    assert inspect_stage(state)['edit']['baseline_rgba_sha256'] == sha256(baseline).hexdigest()
    with pytest.raises(AppError) as error:
        change(state, [paint(0, 0)])
    assert error.value.kind == 'denied'
    changed = change(state, [paint(1, 1)])
    expected = bytearray(baseline)
    expected[20:24] = bytes([0, 0, 0, 255])
    assert composite(changed['document']) == bytes(expected)
    assert changed['document']['layers'][:2] == before['layers'] and original == before


def test_shared_guidance_exposes_the_contract_and_its_limits():
    from python.modules.graphics.editor.skill import call
    assert call(dict(command='discover'))['version'] == '1.10.0'
    guide = call(dict(command='load', section='workflow'))['content']
    for phrase in ('No extra plan fields except optional edit=', '1-256 inclusive', '2048 characters',
                   'frozen', 'atomically', 'draft_read/diagnostics', 'untrusted descriptive data',
                   'not original source pixels', 'new approved draft', 'not artistic approval'):
        assert phrase in guide


@pytest.mark.parametrize('pixel_prefix', [False, True])
def test_pixel_workflow_refuses_svg_atomically(pixel_prefix):
    state = begin(new_document('pixel_only', 'Pixel-only fixture', 4, 4), ROLES, 'Pixels only', 'none')
    before = copy.deepcopy(state)
    source = '<svg viewBox="0 0 4 4"><rect data-role="body" fill="#143cc8" x="1" y="1" width="2" height="2"/></svg>'
    operations = [dict(op='svg', source=source)]
    if pixel_prefix: operations.insert(0, paint(3, 3))
    with pytest.raises(AppError) as error:
        change(state, operations)
    assert error.value.kind == 'invalid_input' and source not in str(error.value)
    assert state == before and 'svg_seed' not in state and 'svg' not in inspect_stage(state)
    assert inspect_stage(change(state, [paint(1, 1)]))['opaque_pixels'] == 1


def test_pixel_guidance_does_not_advertise_svg():
    from python.modules.graphics.editor.skill import call
    discover = call(dict(command='discover'))
    assert discover['version'] == '1.10.0'
    for section in discover['sections']:
        assert 'svg' not in call(dict(command='load', section=section))['content'].lower()
