"""Bounded planar face bevel built on the authored polygon/inset primitive."""
from .inset import InsetError, apply as apply_inset, prepare as prepare_inset
from .indexed_mesh import triangulate
import math


class BevelError(ValueError):
    pass


def prepare(geometry, face_id, distance, depth=0.0):
    if isinstance(depth, bool) or not isinstance(depth, (int, float)):
        raise BevelError('Bevel depth must be a finite number.')
    try:
        plan = prepare_inset(geometry, face_id, distance)
    except InsetError as error:
        raise BevelError(str(error)) from error
    normal = triangulate({'vertices': geometry['vertices'], 'faces': [plan['face']]} )[0]['normal']
    if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in normal):
        raise BevelError('Bevel normal is not finite.')
    plan['positions'] = [[point[index] + normal[index] * float(depth) for index in range(3)]
                         for point in plan['positions']]
    return plan


def apply(geometry, plan, fresh):
    apply_inset(geometry, plan, fresh)
