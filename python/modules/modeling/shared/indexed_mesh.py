"""Bounded indexed polygon source validation and deterministic render tessellation."""
import math
import re

ID = re.compile(r'[A-Za-z0-9_-]{1,64}\Z', re.ASCII)
MAX_VERTICES, MAX_FACES, MAX_CORNERS, MAX_TOTAL_CORNERS = 20000, 10000, 64, 8192
MAX_UV = 12000000


def _fail(message):
    raise ValueError(message)


def _keys(row, allowed, required):
    if not isinstance(row, dict) or set(row) - set(allowed) or set(required) - set(row):
        _fail('Editable mesh has missing or unsupported fields.')


def _id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        _fail('Editable mesh component ID is invalid.')
    return value


def _vec(value, length, bound):
    if not isinstance(value, list) or len(value) != length:
        _fail('Editable mesh coordinate has an invalid dimension.')
    if any(type(v) not in (int, float) or abs(v) > bound or not math.isfinite(v) for v in value):
        _fail('Editable mesh coordinates must be finite and bounded.')
    return [float(v) + 0.0 for v in value]


def _cross2(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _newell(points):
    origin = points[0]
    relative = [[point[i] - origin[i] for i in range(3)] for point in points]
    pairs = list(zip(relative[1:-1], relative[2:]))
    return [math.fsum(left[a] * right[b] - left[b] * right[a] for left, right in pairs)
            for a, b in ((1, 2), (2, 0), (0, 1))]


def _project(point, axis):
    return [point[i] for i in range(3) if i != axis]


def _on_segment(a, b, p, epsilon):
    return (min(a[0], b[0]) - epsilon <= p[0] <= max(a[0], b[0]) + epsilon
            and min(a[1], b[1]) - epsilon <= p[1] <= max(a[1], b[1]) + epsilon)


def _intersects(a, b, c, d, linear_epsilon, area_epsilon):
    ab_c, ab_d = _cross2(a, b, c), _cross2(a, b, d)
    cd_a, cd_b = _cross2(c, d, a), _cross2(c, d, b)
    if ((ab_c > area_epsilon and ab_d < -area_epsilon or ab_c < -area_epsilon and ab_d > area_epsilon)
            and (cd_a > area_epsilon and cd_b < -area_epsilon or cd_a < -area_epsilon and cd_b > area_epsilon)):
        return True
    return ((abs(ab_c) <= area_epsilon and _on_segment(a, b, c, linear_epsilon))
            or (abs(ab_d) <= area_epsilon and _on_segment(a, b, d, linear_epsilon))
            or (abs(cd_a) <= area_epsilon and _on_segment(c, d, a, linear_epsilon))
            or (abs(cd_b) <= area_epsilon and _on_segment(c, d, b, linear_epsilon)))


def _area(points):
    return math.fsum(points[i][0] * points[(i + 1) % len(points)][1]
                     - points[(i + 1) % len(points)][0] * points[i][1]
                     for i in range(len(points))) * 0.5


def _inside_triangle(point, a, b, c, orientation, epsilon):
    return all(orientation * value >= -epsilon for value in (
        _cross2(a, b, point), _cross2(b, c, point), _cross2(c, a, point)))


def _triangulate(points):
    """Ear-clip one simple projected loop, choosing the first eligible source corner."""
    extent = max(max(p[0] for p in points) - min(p[0] for p in points),
                 max(p[1] for p in points) - min(p[1] for p in points))
    linear_epsilon = max(extent * 1e-12, 1e-15)
    area_epsilon = max(extent * extent * 1e-12, 1e-30)
    signed = _area(points)
    if not math.isfinite(signed) or abs(signed) <= area_epsilon:
        _fail('Editable mesh face is degenerate.')
    orientation = 1.0 if signed > 0 else -1.0
    count = len(points)
    for i in range(count):
        a, b = i, (i + 1) % count
        for j in range(i + 1, count):
            c, d = j, (j + 1) % count
            if a == c or a == d or b == c or b == d:
                continue
            if _intersects(points[a], points[b], points[c], points[d], linear_epsilon, area_epsilon):
                _fail('Editable mesh face is self-intersecting.')
    remaining, triangles = list(range(count)), []
    while len(remaining) > 3:
        ear = None
        for at, current in enumerate(remaining):
            previous, following = remaining[at - 1], remaining[(at + 1) % len(remaining)]
            if orientation * _cross2(points[previous], points[current], points[following]) <= area_epsilon:
                continue
            if any(_inside_triangle(points[index], points[previous], points[current],
                                     points[following], orientation, area_epsilon)
                   for index in remaining if index not in (previous, current, following)):
                continue
            ear = (at, (previous, current, following))
            break
        if ear is None:
            _fail('Editable mesh face cannot be deterministically triangulated.')
        triangles.append(ear[1])
        remaining.pop(ear[0])
    if orientation * _cross2(*(points[index] for index in remaining)) <= area_epsilon:
        _fail('Editable mesh triangulation produced a degenerate triangle.')
    triangles.append(tuple(remaining))
    return triangles


def validate_geometry(value, materials):
    """Return canonical source geometry and its exact polygon triangle count."""
    _keys(value, {'vertices', 'faces', 'uv_islands'}, {'vertices', 'faces', 'uv_islands'})
    raw_vertices, raw_faces, raw_islands = value['vertices'], value['faces'], value['uv_islands']
    if (not isinstance(raw_vertices, list) or not 3 <= len(raw_vertices) <= MAX_VERTICES
            or not isinstance(raw_faces, list) or not 1 <= len(raw_faces) <= MAX_FACES
            or not isinstance(raw_islands, list) or not 1 <= len(raw_islands) <= MAX_FACES):
        _fail('Editable mesh component count exceeds its bounded range.')
    vertices, vertex_ids = [], set()
    for row in raw_vertices:
        _keys(row, {'id', 'position'}, {'id', 'position'})
        ident = _id(row['id'])
        if ident in vertex_ids:
            _fail('Editable mesh vertex IDs must be unique.')
        vertex_ids.add(ident)
        vertices.append(dict(id=ident, position=_vec(row['position'], 3, 1e6)))
    vertex_map = {row['id']: row['position'] for row in vertices}
    faces, face_ids, corner_ids, memberships, edge_uses = [], set(), set(), {}, {}
    total_corners = 0
    triangle_total = 0
    for raw in raw_faces:
        _keys(raw, {'id', 'material', 'uv_island', 'corners'},
              {'id', 'material', 'uv_island', 'corners'})
        face_id, island_id = _id(raw['id']), _id(raw['uv_island'])
        if face_id in face_ids:
            _fail('Editable mesh face IDs must be unique.')
        if not isinstance(raw['material'], str) or raw['material'] not in materials:
            _fail('Editable mesh face material reference is invalid.')
        corners_raw = raw['corners']
        if not isinstance(corners_raw, list) or not 3 <= len(corners_raw) <= MAX_CORNERS:
            _fail('Editable mesh face corner count exceeds its bounded range.')
        total_corners += len(corners_raw)
        if total_corners > MAX_TOTAL_CORNERS:
            _fail('Editable mesh total corner budget is exhausted.')
        corners, local_vertices = [], []
        for corner in corners_raw:
            _keys(corner, {'id', 'vertex', 'uv'}, {'id', 'vertex', 'uv'})
            corner_id, vertex_id = _id(corner['id']), _id(corner['vertex'])
            if corner_id in corner_ids or vertex_id not in vertex_map or vertex_id in local_vertices:
                _fail('Editable mesh corner reference or ID is invalid.')
            corner_ids.add(corner_id)
            local_vertices.append(vertex_id)
            corners.append(dict(id=corner_id, vertex=vertex_id, uv=_vec(corner['uv'], 2, MAX_UV)))
        points = [vertex_map[vertex_id] for vertex_id in local_vertices]
        normal = _newell(points)
        length = math.sqrt(math.fsum(v * v for v in normal))
        extent = max(max(p[i] for p in points) - min(p[i] for p in points) for i in range(3))
        if not math.isfinite(length) or length <= max(extent * extent * 1e-12, 1e-30):
            _fail('Editable mesh face is degenerate.')
        unit = [v / length for v in normal]
        tolerance = max(extent * 1e-9, 1e-12)
        if any(abs(math.fsum(unit[i] * (point[i] - points[0][i]) for i in range(3))) > tolerance
               for point in points[1:]):
            _fail('Editable mesh face must be planar.')
        axis = max(range(3), key=lambda i: (abs(unit[i]), -i))
        projected = [_project(point, axis) for point in points]
        triangles = _triangulate(projected)
        triangle_total += len(triangles)
        face_ids.add(face_id)
        memberships[face_id] = island_id
        face = dict(id=face_id, material=raw['material'], uv_island=island_id, corners=corners)
        faces.append(face)
        for i, left in enumerate(corners):
            right = corners[(i + 1) % len(corners)]
            key = tuple(sorted((left['vertex'], right['vertex'])))
            edge_uses.setdefault(key, []).append((left, right, face))
    island_adjacency = {face_id: set() for face_id in face_ids}
    for uses in edge_uses.values():
        if len(uses) > 2:
            _fail('Editable mesh edge has more than two incident faces.')
        if len(uses) == 2:
            left_a, right_a, face_a = uses[0]
            left_b, right_b, face_b = uses[1]
            if left_a['vertex'] != right_b['vertex'] or right_a['vertex'] != left_b['vertex']:
                _fail('Editable mesh adjacent face winding is inconsistent.')
            if face_a['uv_island'] == face_b['uv_island']:
                island_adjacency[face_a['id']].add(face_b['id'])
                island_adjacency[face_b['id']].add(face_a['id'])
                uv_by_vertex_a = {left_a['vertex']: left_a['uv'], right_a['vertex']: right_a['uv']}
                uv_by_vertex_b = {left_b['vertex']: left_b['uv'], right_b['vertex']: right_b['uv']}
                if any(uv_by_vertex_a[key] != uv_by_vertex_b[key] for key in uv_by_vertex_a):
                    _fail('Editable mesh UV island has a discontinuous shared edge.')
    islands, island_ids, island_faces = [], set(), set()
    for raw in raw_islands:
        _keys(raw, {'id', 'faces'}, {'id', 'faces'})
        island_id = _id(raw['id'])
        if island_id in island_ids or not isinstance(raw['faces'], list) or not raw['faces']:
            _fail('Editable mesh UV island is invalid.')
        if any(not isinstance(face, str) or not ID.fullmatch(face) or face in island_faces or face not in face_ids
               for face in raw['faces']) or len(set(raw['faces'])) != len(raw['faces']):
            _fail('Editable mesh UV island face membership is invalid.')
        if any(memberships[face] != island_id for face in raw['faces']):
            _fail('Editable mesh face references a different UV island.')
        pending, connected = [raw['faces'][0]], set()
        members = set(raw['faces'])
        while pending:
            face = pending.pop()
            if face in connected:
                continue
            connected.add(face)
            pending.extend(island_adjacency[face] & members - connected)
        if connected != members:
            _fail('Editable mesh UV island faces must be edge-connected.')
        island_ids.add(island_id)
        island_faces.update(raw['faces'])
        islands.append(dict(id=island_id, faces=list(raw['faces'])))
    if island_faces != face_ids or set(memberships.values()) != island_ids:
        _fail('Every editable mesh face must belong to exactly one UV island.')
    return dict(vertices=vertices, faces=faces, uv_islands=islands), triangle_total


def triangulate(geometry):
    """Derived triangles retain source face and ordered corner IDs."""
    vertex_map = {row['id']: row['position'] for row in geometry['vertices']}
    result = []
    for face in geometry['faces']:
        corners = face['corners']
        points = [vertex_map[row['vertex']] for row in corners]
        normal = _newell(points)
        length = math.sqrt(math.fsum(v * v for v in normal))
        unit = [v / length for v in normal]
        axis = max(range(3), key=lambda i: (abs(unit[i]), -i))
        for triangle in _triangulate([_project(point, axis) for point in points]):
            result.append(dict(face_id=face['id'], material=face['material'],
                vertex_ids=[corners[index]['vertex'] for index in triangle],
                corner_ids=[corners[index]['id'] for index in triangle],
                positions=[points[index] for index in triangle],
                uvs=[corners[index]['uv'] for index in triangle], normal=[-value for value in unit]))
    return result


def render(geometry):
    """Build deterministic material surfaces and top-level compatibility arrays."""
    surfaces = {}
    provenance, vertices, normals, indices, uvs, material_rows = [], [], [], [], [], []
    for triangle in triangulate(geometry):
        material = triangle['material']
        if material not in surfaces:
            surfaces[material] = dict(material=material, vertices=[], normals=[], indices=[], uvs=[], provenance=[])
            material_rows.append(surfaces[material])
        surface = surfaces[material]
        start = len(surface['vertices'])
        surface['vertices'].extend(triangle['positions'])
        surface['normals'].extend([triangle['normal']] * 3)
        surface['uvs'].extend(triangle['uvs'])
        surface['indices'].extend((start, start + 1, start + 2))
        surface['provenance'].append(dict(face_id=triangle['face_id'], corner_ids=triangle['corner_ids']))
    ranges = []
    for surface in material_rows:
        start = len(vertices)
        base = start
        vertices.extend(surface['vertices'])
        normals.extend(surface['normals'])
        uvs.extend(surface['uvs'])
        indices.extend(base + index for index in surface['indices'])
        provenance.extend(surface['provenance'])
        ranges.append(dict(material=surface['material'], start_index=len(indices)-len(surface['indices']),
                           index_count=len(surface['indices'])))
    return dict(vertices=vertices, normals=normals, indices=indices, uvs=uvs,
                provenance=provenance, surfaces=material_rows, surface_ranges=ranges,
                front_face='clockwise')
