"""Exact rational distances and winding, independent of mesh construction policy."""
from fractions import Fraction as F
from ..geometry import Triangle, coplanar, distance_sq, dot, overlap_area, point
from ..domain import inspect_pairs
from ..profile import Budget


def tri(vertices, owner='a'):
    return Triangle(owner, 0, tuple(point(p) for p in vertices))


def test_exact_parallel_separation_and_point_edge_closest_features():
    a = tri([[0, 0, 0], [1, 0, 0], [0, 1, 0]])
    b = tri([[0, 0, F(1, 7)], [1, 0, F(1, 7)], [0, 1, F(1, 7)]], 'b')
    assert distance_sq(a, b) == F(1, 49)
    c = tri([[2, 0, 0], [3, 0, 0], [2, 1, 0]], 'c')
    assert distance_sq(a, c) == 1


def test_crossing_faces_and_edge_contact_have_zero_distance_not_positive_area():
    a = tri([[0, 0, 0], [1, 0, 0], [0, 1, 0]])
    b = tri([[F(1, 4), F(1, 4), -1], [F(1, 4), F(1, 4), 1], [1, 1, 0]], 'b')
    assert distance_sq(a, b) == 0 and not coplanar(a, b)
    c = tri([[1, 0, 0], [1, 1, 0], [0, 1, 0]], 'c')
    assert distance_sq(a, c) == 0 and overlap_area(a, c) == 0


def test_exact_same_and_opposed_winding_do_not_share_the_same_culling_claim():
    vertices = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    a, b = tri(vertices), tri(list(reversed(vertices)), 'b')
    assert overlap_area(a, b) == F(1, 2)
    assert dot(a.normal, b.normal) < 0
    assert overlap_area(a, a) == F(1, 2) and dot(a.normal, a.normal) > 0


def test_no_nanometre_epsilon_can_erase_positive_rational_area():
    a = tri([[0, 0, 0], [F(1, 10**20), 0, 0], [0, F(1, 10**20), 0]])
    assert overlap_area(a, a) == F(1, 2*10**40)


def test_source_opposed_planes_are_not_exempt_if_binary32_separates_them():
    epsilon = F(1, 2**20)
    a = tri([[99, 0, 99], [100, 0, 100], [99, 1, 100]])
    b = tri([[99, 1+epsilon, 100+epsilon], [100, epsilon, 100+epsilon],
             [99, epsilon, 99+epsilon]], 'b')
    assert coplanar(a, b) and dot(a.normal, b.normal) < 0
    assert overlap_area(a, b) > 0
    _, count, _ = inspect_pairs({'a': [a], 'b': [b]}, Budget())
    assert count > 0  # rounded front half-spaces can overlap in a thin slab


def test_motion_refusal_state_is_independent_of_retained_finding_details():
    at = lambda z, owner='a': tri([[0, 0, z], [1, 0, z], [0, 1, z]], owner)
    rows = {'a': [at(F('-0.5')), at(0)], 'b': [at(F('.01'), 'b')]}
    findings, count, midpoint_unresolved = inspect_pairs(rows,
        Budget({'max_findings': 0}), tube=F('.5'), moving={'a'}, interval=(0, 1))
    assert count == 2 and midpoint_unresolved is True
    assert not findings[0]['midpoint_clearance_unresolved']  # real witness was omitted
