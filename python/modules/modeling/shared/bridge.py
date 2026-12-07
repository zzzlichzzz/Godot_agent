"""Pure bridge construction between two selected open polygon boundaries."""
from copy import deepcopy
from .indexed_mesh import validate_geometry


class BridgeError(ValueError):
    pass


def _edge_uses(faces):
    result = {}
    for face in faces:
        for left, right in zip(face['corners'], face['corners'][1:] + face['corners'][:1]):
            result.setdefault(tuple(sorted((left['vertex'], right['vertex']))), []).append(
                (left['vertex'], right['vertex']))
    return result


def _temp_id(used, prefix):
    index = 0
    while f'__{prefix}_{index}' in used:
        index += 1
    value = f'__{prefix}_{index}'
    used.add(value)
    return value


def prepare(geometry, face_a, face_b):
    first = next((row for row in geometry['faces'] if row['id'] == face_a), None)
    second = next((row for row in geometry['faces'] if row['id'] == face_b), None)
    if first is None or second is None:
        raise BridgeError('Bridge face ID not found.')
    if first['id'] == second['id'] or len(first['corners']) != len(second['corners']):
        raise BridgeError('Bridge requires distinct boundaries with equal corner counts.')
    if first['material'] != second['material']:
        raise BridgeError('Bridge requires matching boundary materials.')
    uses = _edge_uses(geometry['faces'])
    edges_a = [tuple(sorted((left['vertex'], right['vertex']))) for left, right in
               zip(first['corners'], first['corners'][1:] + first['corners'][:1])]
    edges_b = [tuple(sorted((left['vertex'], right['vertex']))) for left, right in
               zip(second['corners'], second['corners'][1:] + second['corners'][:1])]
    if any(len(uses[edge]) != 1 for edge in edges_a + edges_b):
        raise BridgeError('Bridge requires two fully open polygon boundaries.')
    vertices_a = {row['vertex'] for row in first['corners']}
    vertices_b = {row['vertex'] for row in second['corners']}
    if vertices_a & vertices_b:
        raise BridgeError('Bridge boundaries must not share source vertices.')
    vertex_map = {row['id']: row['position'] for row in geometry['vertices']}
    count = len(first['corners'])
    choices = []
    for offset in range(count):
        loop_b = [second['corners'][(offset - index) % count] for index in range(count)]
        cost = sum(sum((vertex_map[first['corners'][index]['vertex']][axis] -
                        vertex_map[loop_b[index]['vertex']][axis]) ** 2 for axis in range(3))
                   for index in range(count))
        choices.append((cost, offset, loop_b))
    _, _, loop_b = min(choices, key=lambda row: (row[0], row[1]))

    used_ids = {item['id'] for key in ('vertices', 'faces', 'uv_islands')
                for item in geometry[key]}
    used_ids.update(corner['id'] for face in geometry['faces'] for corner in face['corners'])
    candidate = deepcopy(geometry)
    candidate['faces'] = [row for row in candidate['faces'] if row['id'] not in (face_a, face_b)]
    candidate['uv_islands'] = [row for row in candidate['uv_islands']
                               if face_a not in row['faces'] and face_b not in row['faces']]
    new_faces = []
    for index in range(count):
        following = (index + 1) % count
        face_id, island_id = _temp_id(used_ids, 'bridge_face'), _temp_id(used_ids, 'bridge_island')
        source_corners = [first['corners'][index], loop_b[index], loop_b[following],
                          first['corners'][following]]
        corners = [dict(id=_temp_id(used_ids, 'bridge_corner'), vertex=row['vertex'],
                        uv=[[0, 0], [1, 0], [1, 1], [0, 1]][corner_index])
                   for corner_index, row in enumerate(source_corners)]
        new_faces.append(dict(id=face_id, material=first['material'], uv_island=island_id,
                              corners=corners))
        candidate['faces'].append(new_faces[-1])
        candidate['uv_islands'].append(dict(id=island_id, faces=[face_id]))
    try:
        validate_geometry(candidate, {row['material'] for row in geometry['faces']})
    except ValueError as error:
        raise BridgeError(f'Bridge geometry is invalid: {error}') from error
    return dict(first=first, second=second, loop_a=first['corners'], loop_b=loop_b,
                count=count, new_faces=new_faces, triangle_delta=4)


def apply(geometry, plan, fresh):
    removed = {plan['first']['id'], plan['second']['id']}
    geometry['faces'][:] = [row for row in geometry['faces'] if row['id'] not in removed]
    for island in list(geometry['uv_islands']):
        island['faces'][:] = [face for face in island['faces'] if face not in removed]
        if not island['faces']:
            geometry['uv_islands'].remove(island)
    for template in plan['new_faces']:
        island_id = fresh()
        face_id = fresh()
        corners = [dict(id=fresh(), vertex=row['vertex'], uv=deepcopy(row['uv']))
                   for row in template['corners']]
        geometry['faces'].append(dict(id=face_id, material=template['material'],
                                      uv_island=island_id, corners=corners))
        geometry['uv_islands'].append(dict(id=island_id, faces=[face_id]))
