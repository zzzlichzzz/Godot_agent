"""Pure controlled diagonal split for one authored polygon face."""
from copy import deepcopy
from .indexed_mesh import validate_geometry


class SplitError(ValueError):
    pass


def _temp_id(used, prefix):
    index = 0
    while f'__{prefix}_{index}' in used:
        index += 1
    value = f'__{prefix}_{index}'
    used.add(value)
    return value


def prepare(geometry, face_id, corner_a, corner_b):
    face = next((row for row in geometry['faces'] if row['id'] == face_id), None)
    if face is None:
        raise SplitError('Editable mesh face ID not found.')
    corners = face['corners']
    indexes = [next((index for index, row in enumerate(corners) if row['id'] == corner), -1)
               for corner in (corner_a, corner_b)]
    if -1 in indexes or indexes[0] == indexes[1]:
        raise SplitError('Split corners must address two distinct corners of the face.')
    first, second = sorted(indexes)
    if second - first in (1, len(corners) - 1):
        raise SplitError('Split diagonal must not be a boundary edge.')
    loop_a, loop_b = corners[first:second + 1], corners[second:] + corners[:first + 1]
    if len(loop_a) < 3 or len(loop_b) < 3:
        raise SplitError('Split diagonal must produce two polygon faces.')
    candidate = deepcopy(geometry)
    source = next(row for row in candidate['faces'] if row['id'] == face_id)
    source['corners'] = deepcopy(loop_a)
    used = {item['id'] for key in ('vertices', 'faces', 'uv_islands') for item in candidate[key]}
    used.update(corner['id'] for row in candidate['faces'] for corner in row['corners'])
    new_id = _temp_id(used, 'split_face')
    new_island = face['uv_island']
    new_corners = [dict(corner, id=_temp_id(used, 'split_corner')) for corner in loop_b]
    candidate['faces'].append(dict(id=new_id, material=face['material'], uv_island=new_island,
                                   corners=new_corners))
    island = next(row for row in candidate['uv_islands'] if row['id'] == face['uv_island'])
    island['faces'].append(new_id)
    try:
        validate_geometry(candidate, {row['material'] for row in candidate['faces']})
    except ValueError as error:
        raise SplitError(f'Split diagonal is invalid: {error}') from error
    return dict(face=face, loop_a=loop_a, loop_b=loop_b, triangle_delta=0)


def apply(geometry, plan, fresh):
    source = next(row for row in geometry['faces'] if row['id'] == plan['face']['id'])
    source['corners'] = deepcopy(plan['loop_a'])
    face_id = fresh()
    copied = [dict(corner, id=fresh()) for corner in plan['loop_b']]
    geometry['faces'].append(dict(id=face_id, material=source['material'],
                                  uv_island=source['uv_island'], corners=copied))
    island = next(row for row in geometry['uv_islands'] if row['id'] == source['uv_island'])
    island['faces'].append(face_id)
