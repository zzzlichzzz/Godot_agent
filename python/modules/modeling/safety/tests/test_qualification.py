"""Hand-enumerated acceptance and refusal cases through the public safety port."""
from copy import deepcopy
import hashlib
import json
import struct
import pytest
from ..api import ModelSafety
from .support import box, core, document, hinge


def codes(report):
    return {row['code'] for row in report['reasons']} | {row['code'] for row in report['findings']}


def test_valid_source_and_conditional_qualification_are_separate_and_immutable():
    port, service = core(), ModelSafety()
    doc = document(box('a', [-.5, 0, 0]), box('b', [.5, 0, 0]))
    original, snapshot = deepcopy(doc), port.serialize(doc)
    result = service.qualify(port, doc)
    assert result['document_valid'] is True and result['qualification'] == 'qualified'
    assert result['source_digest'] == hashlib.sha256(snapshot).hexdigest()
    assert result['renderer_evidence'] == 'not_attested'
    assert result['claim'] == 'conditional_world_baked_numeric_model'
    assert .038 < result['clearance_m'] < .039
    assert result['coverage']['complete'] is True
    assert result == service.qualify(port, doc)
    assert port.serialize(doc) == snapshot and doc == original


def test_invalid_document_is_not_a_valid_but_safe_empty_result():
    report = ModelSafety().qualify(core(), {})
    assert report['document_valid'] is False
    assert report['qualification'] == 'unverified' and 'invalid_document' in codes(report)


@pytest.mark.parametrize('change,reason', [
    ('material', 'unsupported_material'), ('radius', 'model_radius_out_of_profile'),
    ('coordinate', 'world_coordinate_out_of_profile'), ('empty', 'empty_geometry'),
])
def test_valid_but_outside_profile_remains_editable(change, reason):
    doc = document(box('part'))
    if change == 'material': doc['materials'][0]['color'][3] = .5
    if change == 'radius': doc['elements'][0]['geometry']['size'] = [5, .25, .25]
    if change == 'coordinate': doc['elements'][0]['position'] = [101, 0, 0]
    if change == 'empty': doc['elements'] = []
    report = ModelSafety().qualify(core(), doc)
    assert report['document_valid'] is True and report['qualification'] == 'unverified'
    assert reason in codes(report)


def test_coincident_same_facing_positive_area_is_addressed_unsafe():
    report = ModelSafety().qualify(core(), document(box('a'), box('b')))
    assert report['qualification'] == 'unsafe'
    issue = next(row for row in report['findings'] if row['code'] == 'same_facing_overlap')
    assert issue['pair'] == ['a', 'b']
    assert len(issue['triangles']) == 2 and len(issue['normals_world']) == 2
    assert issue['repair_applied'] is False


def test_close_parallel_surfaces_do_not_inherit_advisory_empty_success():
    doc = document(box('a', size=[1, 1, .01]), box('b', [0, 0, .010001], [1, 1, .01]))
    report = ModelSafety().qualify(core(), doc)
    assert report['qualification'] != 'qualified'
    assert 'clearance_unresolved' in codes(report)


@pytest.mark.parametrize('position', [[.25, 0, 0], [.25, .25, 0]])
def test_opposed_face_or_edge_contact_is_not_mislabeled_same_facing(position):
    report = ModelSafety().qualify(core(), document(box('a'), box('b', position)))
    assert report['qualification'] == 'unverified'
    assert 'same_facing_overlap' not in codes(report)
    assert 'contact_unresolved' in codes(report)


def test_binary32_collapse_within_world_envelope_is_not_safe():
    doc = document(box('tiny', [99, 0, 0], [1e-5, .25, .25],
                       basis=[.01, 0, 0, 0, 1, 0, 0, 0, 1]))
    assert core().validate(doc)
    mesh = core().meshes(doc, ['tiny'])['meshes'][0]
    xs = {struct.unpack('!f', struct.pack('!f', p[0]))[0] for p in mesh['vertices']}
    assert len(xs) == 1  # exact representation counterexample, not a render claim
    report = ModelSafety().qualify(core(), doc)
    assert report['qualification'] == 'unverified'
    assert 'binary32_geometry_collapse' in codes(report)


@pytest.mark.parametrize('budget', ['max_triangles', 'max_pairs', 'max_poses'])
def test_exhausted_analysis_budget_is_never_success(budget):
    doc = document(box('a'), box('b', [1, 0, 0]))
    report = ModelSafety().qualify(core(), doc, budgets={budget: 0})
    assert report['qualification'] == 'unverified'
    assert 'analysis_budget_exhausted' in codes(report)
    assert report['coverage']['complete'] is False


def test_output_budget_does_not_change_unsafe_verdict_and_is_deterministic():
    doc = document(*(box('part_' + str(i)) for i in range(5)))
    service = ModelSafety()
    report = service.qualify(core(), doc, budgets={'max_findings': 1})
    assert report['qualification'] == 'unsafe' and len(report['findings']) == 1
    assert report['findings_truncated'] is True
    assert len(json.dumps(report)) < 16000
    assert report == service.qualify(core(), doc, budgets={'max_findings': 1})


def test_unknown_profile_and_multiple_hinges_are_explicit_unknown():
    doc = document(dict(op='add', id='hinge', type='group'), box('a', parent='hinge'))
    assert 'unknown_profile' in codes(ModelSafety().qualify(core(), doc, profile='unknown'))
    report = ModelSafety().qualify(core(), doc, motions=hinge() * 2)
    assert report['qualification'] == 'unverified' and 'unsupported_motion' in codes(report)
