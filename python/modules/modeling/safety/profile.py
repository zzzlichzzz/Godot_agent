"""Versioned conditional numerical model, exact margins and independent budgets."""
from fractions import Fraction as F
from math import isqrt

PROFILE = 'godot463_compatibility_v1'
U, Q = F(1, 2**24), F(1, 2**24-1)
PI_LO = F('3.14159265358979323846264338327950288419716939937510')
PI_HI = PI_LO + F(1, 10**50)
LIMITS = dict(max_elements=1000, max_triangles=4096, max_pairs=500000,
              max_geometry_ops=4000000, max_poses=513, max_intervals=2048,
              max_findings=64, max_report_bytes=65536)
DEFAULTS = dict(max_elements=256, max_triangles=512, max_pairs=100000,
                max_geometry_ops=500000, max_poses=129, max_intervals=256,
                max_findings=32, max_report_bytes=16384)


def sqrt_up(value):
    """Rational upper enclosure; integer arithmetic, not a libm/ULP assumption."""
    if value < 0:
        raise ValueError('negative square')
    scale = 2**48
    scaled = value * scale**2
    root = isqrt(scaled.numerator // scaled.denominator)
    if F(root**2) < scaled:
        root += 1
    return F(root, scale)


def gamma(operations):
    return operations * U / (1 - operations * U)


POSITION_ERROR = sqrt_up(3 * (100 * U)**2)
DEPTH_ERROR = 4 * gamma(8)
RADIAL_BOUND = 22+POSITION_ERROR
CLEARANCE = 2*POSITION_ERROR + RADIAL_BOUND**2*(2*DEPTH_ERROR+2*Q)/F('.05')


def assumptions():
    return dict(
        godot='4.6.3', renderer='Compatibility', projection='perspective',
        near_min_m=.05, camera_to_model_center_max_m=20, model_radius_max_m=2,
        world_component_max_m=100, material='opaque_single_sided_standard_depth',
        depth_storage='D24_UNORM_or_finer',
        depth_evaluator='normal_binary32_D=A-B/z; A<=2; B/z<=2; at_most_8_rounding_factors_per_term',
        projection_path='ideal_camera_view_projection_then_declared_depth_evaluator; far>=2*near',
        geometry_path='canonical_world_baked_vertices_to_binary32',
        hinge_path='ideal_cardinal_rigid_rotation_then_binary32_world_bake; robust_prism_invariant',
        raster_coverage='exact_shared_edge_coverage; no_unbounded_sample_or_depth_interpolation_error',
        depth_arithmetic_error_per_surface=float(DEPTH_ERROR),
        position_error_per_surface_m=float(POSITION_ERROR),
        depth_step=float(Q), camera_relative_radius_max_m=float(RADIAL_BOUND),
        clearance_formula='2*position_error + (22+position_error)^2*(2*depth_error+2*depth_step)/.05',
        exclusions=['hierarchical_export_rounding', 'unattested_rasterizer', 'custom_depth_or_bias',
                    'transparency', 'shadows', 'external_geometry', 'undeclared_animation'],
        renderer_acceptance_required=True,
    )


class Exhausted(Exception):
    def __init__(self, budget):
        self.budget = budget


class Budget:
    def __init__(self, supplied=None):
        supplied = {} if supplied is None else supplied
        if not isinstance(supplied, dict) or set(supplied)-set(DEFAULTS):
            raise ValueError('unsupported budgets')
        self.limits = dict(DEFAULTS, **supplied)
        for name, value in self.limits.items():
            if type(value) is not int or not 0 <= value <= LIMITS[name]:
                raise ValueError('invalid budget')
        if self.limits['max_report_bytes'] < 4096:
            raise ValueError('report budget below schema minimum')
        self.used = {name: 0 for name in self.limits if name not in ('max_findings', 'max_report_bytes')}

    def take(self, name, count=1):
        key = 'max_' + name
        if self.used[key] + count > self.limits[key]:
            raise Exhausted(key)
        self.used[key] += count
