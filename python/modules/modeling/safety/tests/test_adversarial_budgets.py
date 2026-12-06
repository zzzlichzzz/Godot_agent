"""Exact frontier accounting and refusal before exhausted-budget mesh calls."""
import math
import pytest
from ..api import ModelSafety
from .support import box, core, document, hinge


class Spy:
    def __init__(self, real, forbid_meshes=False):
        self.real, self.forbid_meshes = real, forbid_meshes
        self.mesh_calls, self.degrees = [], []

    def __getattr__(self, name):
        return getattr(self.real, name)

    def meshes(self, document, ids, relative_to='world'):
        self.mesh_calls.append(list(ids))
        if self.forbid_meshes:
            raise AssertionError('exhausted triangle budget called core.meshes')
        return self.real.meshes(document, ids, relative_to)

    def apply(self, document, operations, request_id):
        assert len(operations) == 1 and operations[0]['kind'] == 'rotate'
        self.degrees.append(operations[0]['value'][2])
        return self.real.apply(document, operations, request_id)


@pytest.mark.parametrize('budget', ['max_intervals', 'max_poses'])
@pytest.mark.parametrize('processed,pending,certified,angles', [
    (0, 1, 0, []),
    (1, 2, 0, [45]),
    (2, 1, 1, [45, 22.5]),
    (3, 2, 1, [45, 22.5, 67.5]),
    (4, 3, 1, [45, 22.5, 67.5, 56.25]),
])
def test_pending_frontier_at_initial_split_and_certified_boundaries(budget, processed, pending, certified, angles):
    # Hand-enumerated frontier: split [0,90], certify [0,45], split [45,90],
    # split [45,67.5]. Counts follow leaf conservation, not production stack code.
    radians = math.radians(50.123)
    doc = document(dict(op='add', id='hinge', type='group'),
        box('rotor', [.8, 0, 0], [.001]*3, parent='hinge'),
        box('target', [.8*math.cos(radians), .8*math.sin(radians), 0], [.001]*3))
    port = Spy(core())
    before = port.serialize(doc)
    limit = processed if budget == 'max_intervals' else processed+1
    report = ModelSafety().qualify(port, doc, motions=hinge(), budgets={budget: limit})
    coverage = report['coverage']
    assert report['qualification'] == 'unverified' and coverage['complete'] is False
    assert report['reasons'] == [dict(code='analysis_budget_exhausted', budget=budget)]
    assert coverage['pending_intervals'] == pending
    assert coverage['certified_intervals'] == certified and port.degrees == angles
    assert report['budget_used'][budget] == limit
    assert port.serialize(doc) == before and report['renderer_evidence'] == 'not_attested'


def cylinders(count):
    return document(*(dict(op='add', id='c'+str(i), type='cylinder',
        geometry=dict(radius=.25, height=.5, segments=128)) for i in range(count)))


def test_zero_triangle_budget_refuses_before_any_mesh_allocation():
    port, doc = Spy(core(), forbid_meshes=True), cylinders(100)
    before = port.serialize(doc)
    report = ModelSafety().qualify(port, doc, budgets={'max_triangles': 0})
    assert report['qualification'] == 'unverified' and port.mesh_calls == []
    assert report['reasons'] == [dict(code='analysis_budget_exhausted', budget='max_triangles')]
    assert report['budget_used']['max_triangles'] == 0 and port.serialize(doc) == before


def test_triangle_budget_exhausted_between_parts_prevents_the_next_mesh_call():
    port, doc = Spy(core()), document(box('a'), box('b', [1, 0, 0]))
    report = ModelSafety().qualify(port, doc, budgets={'max_triangles': 12})
    assert report['qualification'] == 'unverified' and port.mesh_calls == [['a']]
    assert report['reasons'] == [dict(code='analysis_budget_exhausted', budget='max_triangles')]
    assert report['budget_used']['max_triangles'] == 12


def test_positive_small_triangle_budget_materializes_only_one_public_part_before_refusal():
    # This is an analysis counter, not a hard mesher memory/CPU cap. A primitive
    # can exceed the remaining count; it must not allocate a 100-part page first.
    port = Spy(core())
    report = ModelSafety().qualify(port, cylinders(2), budgets={'max_triangles': 1})
    assert report['qualification'] == 'unverified' and port.mesh_calls == [['c0']]
    assert report['reasons'] == [dict(code='analysis_budget_exhausted', budget='max_triangles')]
    assert report['budget_used']['max_triangles'] == 0
