"""Closed topology and clockwise winding are measured independently of generation."""
from copy import deepcopy
import math
import pytest

from python.modules.modeling.editor.domain import affine as a
from python.modules.modeling.editor.domain.document import new_document
from python.modules.modeling.editor.domain.operations import apply_batch
from python.modules.modeling.editor.domain.mesh import primitive, transformed, inspect, diagnostics
from python.modules.modeling.editor.domain.query import world_matrices
from python.modules.modeling.editor.domain import surface_conflicts


def element(kind='box', segments=5):
    op = dict(op='add', id='part', type=kind)
    if kind == 'cylinder': op['geometry'] = dict(radius=2, height=3, segments=segments)
    return apply_batch(new_document('m'), [op], 'add')[0]['elements'][0]


@pytest.mark.parametrize('segments', [3, 4, 5, 24, 127, 128])
def test_closed_cylinder_seams_and_exact_triangle_budget(segments):
    mesh = primitive(element('cylinder', segments))
    assert len(mesh['indices'])//3 == 4*segments
    assert inspect(mesh) == []
    # Independent signed volume sum: clockwise triangles give negative volume.
    total = 0
    for i in range(0, len(mesh['indices']), 3):
        p, q, r = [mesh['vertices'][j] for j in mesh['indices'][i:i+3]]
        total += (p[0]*(q[1]*r[2]-q[2]*r[1]) +
                  p[1]*(q[2]*r[0]-q[0]*r[2]) + p[2]*(q[0]*r[1]-q[1]*r[0]))/6
    expected = segments*4*math.sin(2*math.pi/segments)/2*3
    assert total == pytest.approx(-expected, rel=1e-12)


def test_box_has_twelve_clockwise_triangles_and_outward_normals():
    mesh = primitive(element())
    assert len(mesh['indices']) == 36 and len(mesh['vertices']) == 24
    assert inspect(mesh) == []
    for p, n in zip(mesh['vertices'], mesh['normals']):
        assert sum(p[i]*n[i] for i in range(3)) == .5


@pytest.mark.parametrize('basis', [[-2,0,0, 0,3,0, 1,0,4], [2,0,0, 1,3,0, 0,1,4]])
def test_affine_normals_are_inverse_transpose_and_reflection_flips_indices(basis):
    result = transformed(element(), (basis, [5,6,7]))
    assert inspect(result) == []
    # First box face has X normal; affine tangents remain orthogonal to normals.
    n = result['normals'][0]
    assert sum(n[i]*basis[i+3] for i in range(3)) == pytest.approx(0, abs=1e-12)
    assert sum(n[i]*basis[i+6] for i in range(3)) == pytest.approx(0, abs=1e-12)
    assert sum(v*v for v in n) == pytest.approx(1)


@pytest.mark.parametrize('defect,code', [('index','invalid_index'), ('nan','nonfinite_vertex_or_normal'),
    ('normal','invalid_normal'), ('degenerate','degenerate_triangle'), ('hole','open_or_nonmanifold'),
    ('winding','incorrect_winding')])
def test_diagnostics_detect_corruption(defect, code):
    mesh = deepcopy(primitive(element()))
    if defect == 'index': mesh['indices'][0] = len(mesh['vertices'])
    elif defect == 'nan': mesh['vertices'][0][0] = float('nan')
    elif defect == 'normal': mesh['normals'][0] = [0,0,0]
    elif defect == 'degenerate': mesh['indices'][0] = mesh['indices'][1]
    elif defect == 'hole': del mesh['indices'][:3]
    elif defect == 'winding': mesh['indices'][0:2] = reversed(mesh['indices'][0:2])
    assert code in inspect(mesh)


def test_structured_diagnostics_bind_problems_to_ids():
    doc, _ = apply_batch(new_document('m'), [dict(op='add', id='box', type='box')], 'add')
    assert diagnostics(doc, world_matrices(doc)) == dict(triangles=12, parts=1, materials=1,
                                                        issues=[], valid=True)


def test_coplanar_same_facing_parts_report_both_addresses_and_world_witness():
    doc, _ = apply_batch(new_document('m'), [
        dict(op='add', id='body', type='box', name='Body'),
        dict(op='add', id='deco', type='box', name='Overlay')], 'duplicates')

    report = diagnostics(doc, world_matrices(doc))

    assert report['valid'] is True  # diagnosis is advisory; no geometry is changed
    issue = next(row for row in report['issues'] if row['code'] == 'coplanar_surface_overlap')
    assert issue['severity'] == 'warning'
    assert issue['repair_applied'] is False
    assert 'Changing texture alone' in issue['hint']
    assert issue['element_id'] == 'body' and issue['name'] == 'Body'
    assert issue['other_element_id'] == 'deco' and issue['other_name'] == 'Overlay'
    assert isinstance(issue['triangle'], int) and isinstance(issue['other_triangle'], int)
    assert issue['overlap_area'] == pytest.approx(.5)  # witness is one triangle-pair overlap
    assert len(issue['point']) == 3 and all(math.isfinite(value) for value in issue['point'])
    assert len(issue['normal']) == 3
    body_mesh = transformed(doc['elements'][0], world_matrices(doc)['body'])
    face_vertex = body_mesh['indices'][issue['triangle']*3]
    assert issue['normal'] == pytest.approx(body_mesh['normals'][face_vertex])


def test_coplanar_analysis_ignores_opposite_facing_seam_and_separated_parts():
    doc, _ = apply_batch(new_document('m'), [
        dict(op='add', id='left', type='box', position=[-.5, 0, 0]),
        dict(op='add', id='right', type='box', position=[.5, 0, 0]),
        dict(op='add', id='far', type='box', position=[4, 0, 0])], 'touching')

    report = diagnostics(doc, world_matrices(doc))

    assert not [row for row in report['issues'] if row['code'] == 'coplanar_surface_overlap']


def test_coplanar_analysis_compares_composed_transforms_and_reports_positive_area_only():
    doc, _ = apply_batch(new_document('m'), [
        dict(op='add', id='root', type='group', position=[2, 0, 0]),
        dict(op='add', id='a', type='box', parent='root'),
        dict(op='add', id='b', type='box', position=[2, 0, 0])], 'nested')

    report = diagnostics(doc, world_matrices(doc))

    issue = next(row for row in report['issues'] if row['code'] == 'coplanar_surface_overlap')
    assert set((issue['element_id'], issue['other_element_id'])) == {'a', 'b'}
    assert issue['point'][0] == pytest.approx(1.5)
    # One-metre boxes meeting only along an edge are not positive-area overlaps.
    touching, _ = apply_batch(new_document('m'), [
        dict(op='add', id='edge_a', type='box'),
        dict(op='add', id='edge_b', type='box', position=[1, 1, 0])], 'edge')
    edge_report = diagnostics(touching, world_matrices(touching))
    assert not [row for row in edge_report['issues'] if row['code'] == 'coplanar_surface_overlap']


@pytest.mark.parametrize('basis', [[-2, 0, 0, .5, 3, 0, .25, .4, -4],
                                 [-2, 0, 0, .5, 3, 0, .25, .4, 4]])
def test_coplanar_analysis_survives_composed_shear_and_reflection(basis):
    doc, _ = apply_batch(new_document('m'), [
        dict(op='add', id='root', type='group', position=[5, 2, -1], basis=basis),
        dict(op='add', id='a', type='box', parent='root'),
        dict(op='add', id='b', type='box', parent='root')], 'affine-overlap')

    report = diagnostics(doc, world_matrices(doc))

    issue = next(row for row in report['issues'] if row['code'] == 'coplanar_surface_overlap')
    assert issue['overlap_area'] > 0
    assert all(math.isfinite(value) for value in issue['point']+issue['normal'])
    mesh = transformed(doc['elements'][1], world_matrices(doc)['a'])
    vertex = mesh['indices'][issue['triangle']*3]
    assert issue['normal'] == pytest.approx(mesh['normals'][vertex])


def test_coplanar_classifier_uses_scale_aware_tolerance_not_a_large_epsilon():
    def triangle(z):
        return dict(id=str(z), mesh=dict(vertices=[[0, 0, z], [1, 0, z], [0, 1, z]],
                                          indices=[0, 1, 2]))

    near = surface_conflicts.find([triangle(0), triangle(1e-10)])
    separated = surface_conflicts.find([triangle(0), triangle(1e-6)])

    assert len(near) == 1 and near[0]['code'] == 'coplanar_surface_overlap'
    assert separated == []


def test_coplanar_analysis_does_not_label_rotated_nearby_surfaces_as_coplanar():
    doc, _ = apply_batch(new_document('m'), [
        dict(op='add', id='a', type='box'),
        dict(op='add', id='b', type='box', basis=a.euler([.01, .01, .01]))], 'angle')

    report = diagnostics(doc, world_matrices(doc))

    assert not [row for row in report['issues'] if row['code'] == 'coplanar_surface_overlap']


def test_coplanar_analysis_fails_closed_when_pair_budget_is_exhausted(monkeypatch):
    doc, _ = apply_batch(new_document('m'), [
        dict(op='add', id='a', type='box'), dict(op='add', id='b', type='box')], 'budget')
    monkeypatch.setattr(surface_conflicts, 'MAX_TRIANGLE_PAIR_CHECKS', 0)

    report = diagnostics(doc, world_matrices(doc))

    assert report['valid'] is False
    issue = next(row for row in report['issues'] if row['code'] == 'surface_analysis_incomplete')
    assert issue['checked_pairs'] == 0 and issue['severity'] == 'error'


@pytest.mark.parametrize('origin,size', [(0, 1e-5), (999999, 1e-5), (-999999, .001)])
@pytest.mark.parametrize('reverse', [False, True])
def test_small_coplanar_overlap_is_independent_of_world_translation(origin, size, reverse):
    points = [[origin, origin, 0], [origin+size, origin, 0], [origin, origin+size, 0]]
    indices = [0, 2, 1] if reverse else [0, 1, 2]
    parts = [dict(id=id, mesh=dict(vertices=deepcopy(points), indices=indices)) for id in ('a', 'b')]

    issues = surface_conflicts.find(parts)

    assert len(issues) == 1
    assert issues[0]['code'] == 'coplanar_surface_overlap'
    represented_size = points[1][0]-origin
    assert issues[0]['overlap_area'] == pytest.approx(represented_size**2/2, rel=1e-8)
    assert all(origin <= value <= origin+size for value in issues[0]['point'][:2])


def test_surface_findings_have_a_separate_bounded_output_budget():
    import json
    from python.modules.modeling.editor.app import ModelingCore
    core=ModelingCore()
    doc,_=core.apply(core.new('bounded'),[dict(op='add',type='box',id='p'+str(i),
        name='\U0001f600'*256) for i in range(256)],'many-overlaps')

    report=core.diagnose(doc)

    assert len(json.dumps(report,ensure_ascii=True).encode('utf-8'))<2*1024*1024
    assert report['valid'] is False
    issue=next(row for row in report['issues'] if row['code']=='surface_analysis_incomplete')
    assert issue['reason']=='issue_limit' and issue['issue_limit']>0


@pytest.mark.parametrize('edge', [1e-12,1e-16])
def test_near_edge_clipping_does_not_extrapolate_witness_outside_surfaces(edge):
    tolerance=1e-9
    doc,_=apply_batch(new_document('m'),[
        dict(op='add',id='a',type='box',
             basis=[.5-tolerance+edge,.25,0,2*edge,.5,0,0,0,1],
             position=[(-.5-tolerance-edge)/2,-.125,0]),
        dict(op='add',id='b',type='box',basis=[0,1,0,-math.sqrt(3)/2,.5,0,0,0,1],
             position=[math.sqrt(3)/4,-.25,0])], 'near-edge')

    report=diagnostics(doc,world_matrices(doc))

    assert not [row for row in report['issues'] if row['code']=='coplanar_surface_overlap']
