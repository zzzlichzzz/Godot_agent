"""A continuous range must not be certified by a regular sample grid."""
import math
from copy import deepcopy
from ..api import ModelSafety
from .support import box, core, document, hinge


def rotor(target):
    return document(dict(op='add', id='hinge', type='group'),
                    box('rotor', [.8, 0, 0], [.001, .001, .001], parent='hinge'),
                    box('target', target, [.001, .001, .001]))


def test_interior_contact_missed_by_fifteen_degree_samples_is_not_qualified():
    angle = math.radians(7.12345)
    doc = rotor([.8*math.cos(angle), .8*math.sin(angle), 0])
    service, port = ModelSafety(), core()
    # All these real static poses are separated by more than the profile gap.
    for degrees in range(0, 91, 15):
        pose = port.apply(doc, [dict(op='transform', ids=['hinge'], kind='rotate',
            space='local', value=[0, 0, degrees])], 'sample')[0]
        assert service.qualify(port, pose)['qualification'] == 'qualified'
    before = deepcopy(doc)
    report = service.qualify(port, doc, motions=hinge())
    assert report['qualification'] != 'qualified'
    assert report['coverage']['method'] == 'closed_interval_displacement_bounds'
    assert doc == before


def test_complete_clear_hinge_range_has_interval_coverage_not_sample_claim():
    doc = document(dict(op='add', id='hinge', type='group'),
        box('rotor', [.5, 0, 0], [.125, .125, .125], parent='hinge'),
        box('fixed', [0, 0, 1.5], [.125, .125, .125]))
    report = ModelSafety().qualify(core(), doc, motions=hinge(low=-90, high=90))
    assert report['qualification'] == 'qualified'
    coverage = report['coverage']
    assert coverage['complete'] is True and coverage['certified_intervals'] > 0
    assert coverage['range_deg'] == [-90, 90]
    assert coverage['sample_only'] is False


def test_unresolved_midpoint_refuses_without_exhausting_the_pose_budget():
    angle = math.radians(7.12345)
    doc = rotor([.8*math.cos(angle), .8*math.sin(angle), 0])
    report = ModelSafety().qualify(core(), doc, motions=hinge(), budgets={'max_poses': 16})
    assert report['qualification'] == 'unverified'
    assert report['coverage']['poses'] < 16
    assert report['coverage']['pending_intervals'] > 0
    assert 'analysis_budget_exhausted' not in {r['code'] for r in report['reasons']}
    assert any(row.get('midpoint_clearance_unresolved') for row in report['findings'])


def test_motion_finding_truncation_preserves_the_actual_unresolved_pair_count():
    angle = math.radians(7.12345)
    doc = rotor([.8*math.cos(angle), .8*math.sin(angle), 0])
    report = ModelSafety().qualify(core(), doc, motions=hinge(), budgets={'max_findings': 1})
    assert report['qualification'] == 'unverified'
    assert len(report['findings']) == 1 and report['findings_truncated'] is True
    assert report['addressed_findings_total'] == 12*12


def test_sweep_profile_bound_cannot_be_inferred_from_endpoints():
    # Both endpoints coincide; the intermediate circle leaves the fixed radius.
    doc = document(dict(op='add', id='hinge', type='group', position=[-1.5, 0, 0]),
                   box('rotor', [1.5, 0, 0], [.125, .125, .125], parent='hinge'))
    report = ModelSafety().qualify(core(), doc, motions=hinge(high=360))
    assert report['qualification'] == 'unverified'
    assert any(r['code'] == 'swept_model_radius_out_of_profile' for r in report['reasons'])


def test_unsupported_animated_frame_and_subdivision_exhaustion_fail_closed():
    doc = rotor([0, 1, 0])
    doc['elements'][0]['basis'] = [2, 0, 0, 0, 1, 0, 0, 0, 1]
    report = ModelSafety().qualify(core(), doc, motions=hinge())
    assert report['qualification'] == 'unverified'
    assert any(r['code'] == 'unsupported_motion_frame' for r in report['reasons'])
    doc = rotor([.8*math.cos(.3), .8*math.sin(.3), 0])
    report = ModelSafety().qualify(core(), doc, motions=hinge(), budgets={'max_intervals': 0})
    assert report['qualification'] == 'unverified' and report['coverage']['complete'] is False
