"""Exact binary-rational triangle predicates. Float formatting is never a predicate."""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction as F
import math
import struct
from .profile import sqrt_up


def point(values):
    return tuple(F(v) for v in values)


def add(a, b):
    return tuple(x+y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def mul(a, scalar):
    return tuple(x*scalar for x in a)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def norm_up(a):
    return sqrt_up(dot(a, a))


def binary32(value):
    return struct.unpack('!f', struct.pack('!f', value))[0]


@dataclass(frozen=True)
class Triangle:
    owner: str
    index: int
    points: tuple

    @property
    def normal(self):
        a, b, c = self.points
        return cross(sub(c, a), sub(b, a))  # Godot clockwise front winding

    @property
    def bounds(self):
        return tuple((min(p[k] for p in self.points), max(p[k] for p in self.points)) for k in range(3))


def triangles(mesh, rounded=False):
    convert = (lambda p: point([binary32(v) for v in p])) if rounded else point
    vertices = [convert(p) for p in mesh['vertices']]
    indices = mesh['indices']
    return [Triangle(mesh['id'], offset//3, tuple(vertices[i] for i in indices[offset:offset+3]))
            for offset in range(0, len(indices), 3)]


def rounded_triangle(row):
    return Triangle(row.owner, row.index, tuple(point(binary32(v) for v in p) for p in row.points))


def opposed_after_bake(a, b):
    left, right = rounded_triangle(a), rounded_triangle(b)
    return coplanar(left, right) and dot(left.normal, right.normal) < 0


def parallel(a, b):
    return cross(a.normal, b.normal) == (0, 0, 0)


def coplanar(a, b):
    return parallel(a, b) and dot(a.normal, sub(b.points[0], a.points[0])) == 0


def overlap_area(a, b):
    """Strict positive projected area, including arbitrarily small rational overlap."""
    if not coplanar(a, b) or a.normal == (0, 0, 0):
        return F(0)
    axis = max(range(3), key=lambda k: abs(a.normal[k]))
    axes = [k for k in range(3) if k != axis]
    project = lambda p: (p[axes[0]], p[axes[1]])
    polygon, clip = [project(p) for p in a.points], [project(p) for p in b.points]
    def side(p, x, y):
        return (y[0]-x[0])*(p[1]-x[1])-(y[1]-x[1])*(p[0]-x[0])
    orientation = 1 if side(clip[2], clip[0], clip[1]) > 0 else -1
    for x, y in zip(clip, clip[1:]+clip[:1]):
        output = []
        for p, q in zip(polygon, polygon[1:]+polygon[:1]):
            sp, sq = side(p, x, y)*orientation, side(q, x, y)*orientation
            if sp >= 0:
                output.append(p)
            if (sp < 0 < sq) or (sq < 0 < sp):
                t = sp/(sp-sq)
                output.append(tuple(p[k]+t*(q[k]-p[k]) for k in range(2)))
        polygon = output
        if not polygon:
            return F(0)
    return abs(sum(p[0]*q[1]-p[1]*q[0] for p, q in zip(polygon, polygon[1:]+polygon[:1])))/2


def inside(p, triangle):
    a, b, c = triangle.points
    n = cross(sub(b, a), sub(c, a))
    return all(dot(cross(sub(y, x), sub(p, x)), n) >= 0
               for x, y in ((a, b), (b, c), (c, a)))


def edges(triangle):
    a, b, c = triangle.points
    return ((a, b), (b, c), (c, a))


def point_segment_sq(p, a, b):
    direction = sub(b, a)
    denominator = dot(direction, direction)
    t = min(F(1), max(F(0), dot(sub(p, a), direction)/denominator)) if denominator else F(0)
    delta = sub(p, add(a, mul(direction, t)))
    return dot(delta, delta)


def segment_sq(a, b, c, d):
    values = [point_segment_sq(p, x, y) for p, x, y in ((a, c, d), (b, c, d), (c, a, b), (d, a, b))]
    u, v, w = sub(b, a), sub(d, c), sub(a, c)
    aa, bb, cc, dd, ee = dot(u, u), dot(u, v), dot(v, v), dot(u, w), dot(v, w)
    determinant = aa*cc-bb*bb
    if determinant:
        s, t = (bb*ee-cc*dd)/determinant, (aa*ee-bb*dd)/determinant
        if 0 <= s <= 1 and 0 <= t <= 1:
            delta = sub(add(w, mul(u, s)), mul(v, t))
            values.append(dot(delta, delta))
    return min(values)


def point_face_sq(p, triangle):
    n, origin = triangle.normal, triangle.points[0]
    denominator = dot(n, n)
    if not denominator:
        return None
    height = dot(sub(p, origin), n)
    projection = sub(p, mul(n, height/denominator))
    return height*height/denominator if inside(projection, triangle) else None


def edge_hits_face(a, b, triangle):
    n, origin = triangle.normal, triangle.points[0]
    left, right = dot(sub(a, origin), n), dot(sub(b, origin), n)
    if left == 0 and inside(a, triangle):
        return True
    if left*right < 0:
        return inside(add(a, mul(sub(b, a), left/(left-right))), triangle)
    return right == 0 and inside(b, triangle)


def distance_sq(a, b):
    if any(edge_hits_face(x, y, b) for x, y in edges(a)) or any(edge_hits_face(x, y, a) for x, y in edges(b)):
        return F(0)
    values = [segment_sq(x, y, z, w) for x, y in edges(a) for z, w in edges(b)]
    values.extend(d for p in a.points if (d := point_face_sq(p, b)) is not None)
    values.extend(d for p in b.points if (d := point_face_sq(p, a)) is not None)
    return min(values)


def bbox_distance_sq(a, b):
    return sum(max(F(0), low_b-high_a, low_a-high_b)**2
               for (low_a, high_a), (low_b, high_b) in zip(a.bounds, b.bounds))


def convex_boundary(rows, budget):
    """Exact closed convex boundary; no coordinate-quantization welding."""
    vertices = sorted({p for row in rows for p in row.points})
    directed, undirected = Counter(), Counter()
    for row in rows:
        n = row.normal
        if n == (0, 0, 0):
            return 'geometry_collapse'
        for p in vertices:
            budget.take('geometry_ops')
            if dot(n, sub(p, row.points[0])) > 0:
                return 'geometry_not_convex'
        for a, b in edges(row):
            directed[(a, b)] += 1
            undirected[tuple(sorted((a, b)))] += 1
    if any(n != 2 for n in undirected.values()) or any(directed[(b, a)] != n for (a, b), n in directed.items()):
        return 'geometry_not_closed'
    if len(vertices)-len(undirected)+len(rows) != 2:
        return 'geometry_not_single_convex_boundary'
    for i, a in enumerate(rows):
        for b in rows[i+1:]:
            budget.take('geometry_ops')
            if coplanar(a, b) and overlap_area(a, b) > 0:
                return 'geometry_duplicate_interior'
    return None


def reported_normal(row):
    n = [float(v) for v in row.normal]
    length = math.sqrt(sum(v*v for v in n))
    return [v/length for v in n] if length else [0., 0., 0.]
