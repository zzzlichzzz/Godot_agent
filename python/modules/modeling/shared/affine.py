"""Column-major affine math: x' = origin + basis*x, Euler = Rz*Ry*Rx."""
import math

I = [1., 0., 0., 0., 1., 0., 0., 0., 1.]
ZERO = [0., 0., 0.]


def add(x, y):
    return [x[i]+y[i] for i in range(3)]


def sub(x, y):
    return [x[i]-y[i] for i in range(3)]


def mul(x, scalar):
    return [v*scalar for v in x]


def dot(x, y):
    return sum(x[i]*y[i] for i in range(3))


def cross(x, y):
    return [x[1]*y[2]-x[2]*y[1], x[2]*y[0]-x[0]*y[2], x[0]*y[1]-x[1]*y[0]]


def length(x):
    return math.sqrt(dot(x, x))


def normal(x):
    return mul(x, 1/length(x))


def vector(basis, x):
    return [sum(basis[col*3+row]*x[col] for col in range(3)) for row in range(3)]


def matrix(left, right):
    return [v for col in range(3) for v in vector(left, right[col*3:col*3+3])]


def transpose(b):
    return [b[row*3+col] for col in range(3) for row in range(3)]


def determinant(b):
    return dot(b[:3], cross(b[3:6], b[6:9]))


def inverse(b):
    d = determinant(b)
    rows = [mul(cross(b[3:6], b[6:9]), 1/d), mul(cross(b[6:9], b[:3]), 1/d),
            mul(cross(b[:3], b[3:6]), 1/d)]
    return [rows[r][c] for c in range(3) for r in range(3)]


def point(transform, x):
    return add(transform[1], vector(transform[0], x))


def compose(parent, local):
    return matrix(parent[0], local[0]), point(parent, local[1])


def invert(transform):
    b = inverse(transform[0])
    return b, mul(vector(b, transform[1]), -1)


def local(element):
    b = element['basis']
    return b, sub(element['position'], vector(b, element['pivot']))


def assign(element, transform):
    element['basis'] = transform[0]
    element['position'] = add(transform[1], vector(transform[0], element['pivot']))


def euler(degrees):
    x, y, z = [math.radians(v) for v in degrees]
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    rx = [1, 0, 0, 0, cx, sx, 0, -sx, cx]
    ry = [cy, 0, -sy, 0, 1, 0, sy, 0, cy]
    rz = [cz, sz, 0, -sz, cz, 0, 0, 0, 1]
    return matrix(rz, matrix(ry, rx))


def diagonal(v):
    return [v[0], 0, 0, 0, v[1], 0, 0, 0, v[2]]


def reflection(axis):
    v = [1, 1, 1]
    v[axis] = -1
    return diagonal(v)
