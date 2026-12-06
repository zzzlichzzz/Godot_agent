"""Analytic numerical-model obligations; these tests are not renderer evidence."""
from fractions import Fraction as F
from ..profile import CLEARANCE, DEPTH_ERROR, POSITION_ERROR, Q, assumptions


def test_approved_radial_envelope_needs_no_fov_restriction_or_ray_cosine_floor():
    declared = assumptions()
    assert 'fov_each_axis_max_deg' not in declared
    assert 'ray_axial_cosine_lower' not in declared
    radial = 22+POSITION_ERROR
    assert CLEARANCE == 2*POSITION_ERROR+radial**2*(2*DEPTH_ERROR+2*Q)/F('.05')


def test_perspective_depth_gap_bound_covers_arbitrarily_oblique_contributing_rays():
    n, far = F('.05'), F(1000)
    b = far*n/(far-n)
    radial = 22+POSITION_ERROR
    for cosine in (F(1), F(1, 2), F(1, 100), F(1, 400)):
        # Both intersections are in front of the near plane, even at tiny cosine.
        r1, r2 = F(21), F(22)
        assert r1*cosine >= n
        depth_gap = b*(1/r1-1/r2)/cosine
        assert depth_gap >= n*(r2-r1)/radial**2
