"""Closed topology and clockwise winding are measured independently of generation."""
from copy import deepcopy
import math
import pytest

from python.modules.modeling.editor.domain import affine as a
from python.modules.modeling.editor.domain.document import new_document
from python.modules.modeling.editor.domain.operations import apply_batch
from python.modules.modeling.editor.domain.mesh import primitive, transformed, inspect, diagnostics
from python.modules.modeling.editor.domain.query import world_matrices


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
