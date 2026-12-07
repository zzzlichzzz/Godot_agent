"""Pure indexed-polygon extrusion construction; caller owns edit policy/authorization."""
from copy import deepcopy
from python.modules.modeling.shared.indexed_mesh import MAX_UV, triangulate


class ExtrusionError(ValueError):
    pass


def prepare(geometry, face_id, distance):
    face = next((item for item in geometry['faces'] if item['id'] == face_id), None)
    if face is None:
        raise ExtrusionError('Editable mesh face ID not found.')
    corners = face['corners']
    vertices = {item['id']: item['position'] for item in geometry['vertices']}
    normal = triangulate({'vertices': geometry['vertices'], 'faces': [face]})[0]['normal']
    offset = [value * distance for value in normal]
    edge_uses = {}
    for source in geometry['faces']:
        for index, left in enumerate(source['corners']):
            right = source['corners'][(index + 1) % len(source['corners'])]
            key = tuple(sorted((left['vertex'], right['vertex'])))
            edge_uses.setdefault(key, []).append((left['vertex'], right['vertex']))
    boundary = []
    for index, left in enumerate(corners):
        right = corners[(index + 1) % len(corners)]
        uses = edge_uses[tuple(sorted((left['vertex'], right['vertex'])))]
        if len(uses) not in (1, 2):
            raise ExtrusionError('Extrusion requires manifold source edges.')
        boundary.append(len(uses))
    if len(set(boundary)) != 1:
        raise ExtrusionError('Extrusion refuses mixed open and shared boundary edges.')
    isolated = boundary[0] == 1
    old_island = next(item for item in geometry['uv_islands'] if item['id'] == face['uv_island'])
    if len(old_island['faces']) != 1:
        raise ExtrusionError('Extrusion requires the source face to own its UV island.')

    count = len(corners)
    removed_faces = 0 if isolated else 1
    removed_corners = 0 if isolated else count
    if (len(geometry['vertices']) + count > 20000 or
            len(geometry['faces']) + count + 1 - removed_faces > 10000 or
            sum(len(item['corners']) for item in geometry['faces']) + count*5 - removed_corners > 8192):
        raise ExtrusionError('Extrusion would exceed an editable mesh source budget.')
    positions = [[vertices[corner['vertex']][axis] + offset[axis] for axis in range(3)]
                 for corner in corners]
    if any(not (-1e6 <= value <= 1e6) for point in positions for value in point):
        raise ExtrusionError('Extrusion would exceed the finite editable-mesh coordinate budget.')
    perimeter = [0.0]
    for index in range(count):
        left = vertices[corners[index]['vertex']]
        right = vertices[corners[(index + 1) % count]['vertex']]
        perimeter.append(perimeter[-1] + sum((right[axis]-left[axis])**2 for axis in range(3))**0.5)
    if perimeter[-1] > MAX_UV or distance > MAX_UV:
        raise ExtrusionError('Extrusion would exceed the authored UV coordinate budget.')
    triangle_delta = count*2 + (count-2 if isolated else 0)
    return dict(face=face, corners=corners, vertices=vertices, positions=positions,
                perimeter=perimeter, old_island=old_island, isolated=isolated,
                triangle_delta=triangle_delta, distance=distance)


def apply(geometry, plan, fresh):
    corners, face = plan['corners'], plan['face']
    count, distance = len(corners), plan['distance']
    top_vertices = []
    for position in plan['positions']:
        vertex_id = fresh()
        geometry['vertices'].append(dict(id=vertex_id, position=position))
        top_vertices.append(vertex_id)
    top_id, top_island = fresh(), fresh()
    top_corners = [dict(id=fresh(), vertex=top_vertices[index], uv=deepcopy(corner['uv']))
                   for index, corner in enumerate(corners)]
    top_face = dict(id=top_id, material=face['material'], uv_island=top_island,
                    corners=top_corners)
    strip_island, seam_island = fresh(), fresh()
    side_faces = []
    for index, corner in enumerate(corners):
        following = (index+1) % count
        side_faces.append(dict(id=fresh(), material=face['material'],
            uv_island=seam_island if index == count-1 else strip_island, corners=[
                dict(id=fresh(), vertex=corner['vertex'], uv=[plan['perimeter'][index],0.0]),
                dict(id=fresh(), vertex=corners[following]['vertex'], uv=[plan['perimeter'][index+1],0.0]),
                dict(id=fresh(), vertex=top_vertices[following], uv=[plan['perimeter'][index+1],distance]),
                dict(id=fresh(), vertex=top_vertices[index], uv=[plan['perimeter'][index],distance]),
            ]))
    if plan['isolated']:
        face['corners'] = [corners[0], *reversed(corners[1:])]
    else:
        geometry['faces'].remove(face)
        geometry['uv_islands'].remove(plan['old_island'])
    geometry['faces'].extend([top_face, *side_faces])
    geometry['uv_islands'].extend([
        dict(id=top_island, faces=[top_id]),
        dict(id=strip_island, faces=[item['id'] for item in side_faces[:-1]]),
        dict(id=seam_island, faces=[side_faces[-1]['id']]),
    ])
