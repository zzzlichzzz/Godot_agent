"""One local rigid hinge, public-core poses, exact ideal-rotation enclosures."""
from dataclasses import dataclass
from fractions import Fraction as F
import math
from .geometry import add, cross, dot, mul, norm_up, point, sub
from .profile import PI_HI, PI_LO, U, sqrt_up


@dataclass(frozen=True)
class Hinge:
    group: str
    axis: str
    low: F
    high: F
    pivot: tuple
    unit: tuple
    moving: frozenset
    radius: F


def declaration(core, doc, motions, meshes):
    if not isinstance(motions, (list, tuple)) or len(motions) != 1:
        return None, 'unsupported_motion'
    row = motions[0]
    required = {'group', 'axis', 'min_deg', 'max_deg'}
    if not isinstance(row, dict) or set(row) != required or row['axis'] not in ('x', 'y', 'z'):
        return None, 'unsupported_motion'
    if any(type(row[k]) not in (int, float) or not math.isfinite(row[k]) for k in ('min_deg', 'max_deg')):
        return None, 'unsupported_motion'
    low, high = F(row['min_deg']), F(row['max_deg'])
    if low > high or max(abs(low), abs(high)) > 360:
        return None, 'unsupported_motion'
    group = next((e for e in doc['elements'] if e['id'] == row['group'] and e['type'] == 'group'), None)
    if group is None:
        return None, 'unsupported_motion'
    placement = core.placements(doc, [row['group']])['items'][0]
    basis = [point(placement['basis'][i:i+3]) for i in (0, 3, 6)]
    length_sq = dot(basis[0], basis[0])
    if (not length_sq or any(dot(v, v) != length_sq for v in basis)
            or any(dot(basis[i], basis[j]) != 0 for i, j in ((0, 1), (0, 2), (1, 2)))):
        return None, 'unsupported_motion_frame'
    length = sqrt_up(length_sq)
    if length**2 != length_sq:
        return None, 'unsupported_motion_frame'
    unit = mul(basis['xyz'.index(row['axis'])], 1/length)
    # Reflections reverse the local positive rotation under world conjugation.
    if dot(cross(basis[0], basis[1]), basis[2]) < 0:
        unit = mul(unit, -1)
    if sorted(abs(v) for v in unit) != [0, 0, 1]:
        return None, 'unsupported_motion_frame'
    pivot = point(placement['pivot_world'])
    moving = frozenset(placement['descendant_ids']) & frozenset(meshes)
    if not moving:
        return None, 'unsupported_motion'
    radius = max(norm_up(sub(point(p), pivot)) for key in moving for p in meshes[key]['vertices'])
    return Hinge(row['group'], row['axis'], low, high, pivot, unit, moving, radius), None


def prism_robust(rows, axis):
    """A cardinal extrusion stays convex for every ideal angle after f32 rounding.

    Equal projected endpoints round identically; caps remain cardinal planes.
    All polygon support and cap orientations have margins above the perturbation
    determinant bound. This is a full-angle algebraic invariant, not pose samples.
    """
    k = next(i for i, v in enumerate(axis) if v)
    ij = [i for i in range(3) if i != k]
    vertices = {p for row in rows for p in row.points}
    levels = sorted({p[k] for p in vertices})
    error = sqrt_up(2*(100*U)**2)
    if len(levels) != 2 or levels[1]-levels[0] <= 2*100*U:
        return False
    layers = [{(p[ij[0]], p[ij[1]]) for p in vertices if p[k] == level} for level in levels]
    if layers[0] != layers[1]:
        return False
    points = sorted(layers[0])
    det = lambda a, b, c: (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def margin(a, b, c):
        return 2*error*(norm_up(sub(b, a))+norm_up(sub(c, a)))+4*error**2
    lower, upper = [], []
    for sequence, hull in ((points, lower), (list(reversed(points)), upper)):
        for p in sequence:
            while len(hull) >= 2 and det(hull[-2], hull[-1], p) <= 0:
                hull.pop()
            hull.append(p)
    hull = lower[:-1]+upper[:-1]
    if len(hull) < 3:
        return False
    for a, b in zip(hull, hull[1:]+hull[:1]):
        for c in points:
            if c not in (a, b) and det(a, b, c) <= margin(a, b, c):
                return False
    for row in rows:
        if len({p[k] for p in row.points}) == 1:
            a, b, c = [(p[ij[0]], p[ij[1]]) for p in row.points]
            if abs(det(a, b, c)) <= margin(a, b, c):
                return False
    return True


def sweep_envelope(hinge, center):
    radius = norm_up(sub(hinge.pivot, center)) + hinge.radius
    coordinate = max(abs(v) for v in hinge.pivot) + hinge.radius
    return radius, coordinate


def sin_cos_enclosure(degrees):
    theta = degrees*(PI_LO+PI_HI)/360
    sine, cosine, st, ct = theta, F(1), theta, F(1)
    for k in range(1, 21):
        st *= -theta*theta/((2*k)*(2*k+1))
        ct *= -theta*theta/((2*k-1)*(2*k))
        sine, cosine = sine+st, cosine+ct
    # Taylor/Lagrange plus the exact pi enclosure and |sin'|, |cos'| <=1.
    sine_error = abs(theta)**43/math.factorial(43) + abs(degrees)*(PI_HI-PI_LO)/360
    cosine_error = abs(theta)**42/math.factorial(42) + abs(degrees)*(PI_HI-PI_LO)/360
    return sine, cosine, sine_error+cosine_error


def midpoint_pose(core, doc, meshes, hinge, low, high):
    midpoint = (low+high)/2
    value = [0., 0., 0.]
    value['xyz'.index(hinge.axis)] = float(midpoint)
    pose = core.apply(doc, [dict(op='transform', ids=[hinge.group], kind='rotate',
                space='local', value=value)], 'safety_qualification_pose')[0]
    ids = sorted(meshes)
    posed = {}
    for offset in range(0, len(ids), 100):
        posed.update({m['id']: m for m in core.meshes(pose, ids[offset:offset+100])['meshes']})
    sine, cosine, trig_error = sin_cos_enclosure(midpoint)
    delta = F(0)
    seen = set()
    for key in hinge.moving:
        for base, actual in zip(meshes[key]['vertices'], posed[key]['vertices']):
            base, actual = point(base), point(actual)
            if (base, actual) in seen:
                continue
            seen.add((base, actual))
            r = sub(base, hinge.pivot)
            axial = mul(hinge.unit, dot(hinge.unit, r))
            perpendicular = sub(r, axial)
            ideal = add(hinge.pivot, add(axial, add(mul(perpendicular, cosine), mul(cross(hinge.unit, r), sine))))
            delta = max(delta, norm_up(sub(actual, ideal))+norm_up(r)*trig_error)
    angular = (high-low)*PI_HI/360
    tube = hinge.radius*min(F(2), angular)+delta
    return posed, tube
