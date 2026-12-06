"""Closed indexed primitives, Godot clockwise front faces, explicit normals.

Normals and cap/box attribute seams are separate vertices. Topology diagnostics
weld positions, not vertex indices; an attribute seam is not a geometric hole.
"""
import math
from collections import Counter
import python.modules.modeling.editor.domain.affine as a
from .document import UV_FACES, fail, triangle_count
from .surface_conflicts import find as find_surface_conflicts
from python.modules.modeling.shared.indexed_mesh import render as render_editable


def vertices(element):
    g = element['geometry']
    if element['type'] == 'mesh':
        return [row['position'][:] for row in g['vertices']]
    if element['type'] == 'box':
        x, y, z = [v/2 for v in g['size']]
        return [[sx*x, sy*y, sz*z] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    if element['type'] == 'cylinder':
        n, r, h = g['segments'], g['radius'], g['height']/2
        return [[r*math.cos(2*math.pi*i/n), y, r*math.sin(2*math.pi*i/n)]
                for y in (-h, h) for i in range(n)]
    return []


def _axis_length(basis, axis):
    unit = [0., 0., 0.]
    unit[axis] = 1.
    return a.length(a.vector(basis, unit))


def primitive(element, world=None, uv_mode='legacy'):
    if element['type'] == 'mesh':
        return render_editable(element['geometry'])
    vs, normals, indices, uvs = [], [], [], []
    basis = world[0] if world is not None else a.I
    binding = uv_mode if isinstance(uv_mode, dict) else {}
    tiled = binding.get('uv_mode', uv_mode) == 'meter_tile'
    def quad(points, ns, clockwise=True, uv=None):
        start = len(vs)
        vs.extend(points)
        normals.extend(ns)
        uvs.extend(uv or [[0,1],[1,1],[1,0],[0,0]])
        pattern = (0, 2, 1, 0, 3, 2) if clockwise else (0, 1, 2, 0, 2, 3)
        indices.extend(start+i for i in pattern)
    g = element['geometry']
    if element['type'] == 'box':
        half = [v/2 for v in g['size']]
        for axis in range(3):
            # Keep front faces horizontal, side boards upright, and top grain
            # aligned with local X. Geometry order stays independent of UV axes:
            # swapping the latter must not reverse a face under Godot back-face culling.
            point_u, point_v = (axis+1) % 3, (axis+2) % 3
            u, v = ({0:(2,1), 1:(0,2), 2:(0,1)}[axis] if tiled else
                    (point_u, point_v))
            for sign in (-1, 1):
                n = [0, 0, 0]
                n[axis] = sign
                points = []
                for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    p = [0., 0., 0.]
                    p[axis] = sign*half[axis]
                    p[point_u], p[point_v] = su*half[point_u], sv*half[point_v]*sign
                    points.append(p)
                if tiled:
                    scale_u = _axis_length(basis, u)
                    scale_v = _axis_length(basis, v)
                    uv = [[(p[u]+half[u])*scale_u, (p[v]+half[v])*scale_v]
                          for p in points]
                else:
                    uv = None
                quad(points, [n[:] for _ in range(4)], uv=uv)
    elif element['type'] == 'cylinder':
        n, h, r = g['segments'], g['height']/2, g['radius']
        ring = [[math.cos(2*math.pi*i/n), 0., math.sin(2*math.pi*i/n)] for i in range(n)]
        circumference = [0.]
        for i in range(n):
            left, right = ring[i], ring[(i+1) % n]
            edge = [r*(right[k]-left[k]) for k in range(3)]
            circumference.append(circumference[-1]+a.length(a.vector(basis, edge)))
        height_scale = _axis_length(basis, 1)
        for i in range(n):
            j = (i+1) % n
            points = [[r*ring[k][0], y, r*ring[k][2]] for k, y in ((i,-h),(j,-h),(j,h),(i,h))]
            uv = ([[circumference[i], 0], [circumference[i+1], 0],
                   [circumference[i+1], h*2*height_scale], [circumference[i], h*2*height_scale]]
                  if tiled else [[i/n,1],[(i+1)/n,1],[(i+1)/n,0],[i/n,0]])
            quad(points, [ring[k][:] for k in (i,j,j,i)], clockwise=False, uv=uv)
        for sign in (-1, 1):
            start = len(vs)
            vs.append([0., sign*h, 0.])
            vs.extend([[r*p[0], sign*h, r*p[2]] for p in ring])
            normals.extend([[0., sign, 0.] for _ in range(n+1)])
            if tiled:
                scale_x, scale_z = _axis_length(basis, 0), _axis_length(basis, 2)
                uvs.append([.5,.5])
                uvs.extend([[.5+p[0]*r*scale_x,.5+p[2]*r*scale_z] for p in ring])
            else:
                uvs.append([.5,.5])
                uvs.extend([[.5+p[0]*.5,.5+p[2]*.5] for p in ring])
            for i in range(n):
                t = [start, start+1+i, start+1+(i+1) % n]
                indices.extend(t if sign == 1 else [t[0], t[2], t[1]])
    adjustments = binding.get('uv_faces', {})
    if adjustments:
        addressed = {}
        for i, face in enumerate(triangle_faces(element)):
            if face in adjustments:
                for vertex in indices[i*3:i*3+3]: addressed[vertex] = adjustments[face]
        for vertex, rule in addressed.items():
            u, v = uvs[vertex]
            u, v = ((u,v), (-v,u), (-u,-v), (v,-u))[rule['rotation']//90]
            uvs[vertex] = [u*(-1 if rule['flip_u'] else 1)/rule['tile_m'][0],
                           v*(-1 if rule['flip_v'] else 1)/rule['tile_m'][1]]
        if any(abs(v) > 12000000 for uv in uvs for v in uv):
            fail('UV mapping exceeds the native finite UV budget; increase metres per tile.')
    return dict(vertices=vs, normals=normals, indices=indices, uvs=uvs, front_face='clockwise')


def transformed(element, world, uv_mode='legacy', uv_world=None):
    result = primitive(element, world if uv_world is None else uv_world, uv_mode)
    inv_t = a.transpose(a.inverse(world[0]))
    result['vertices'] = [a.point(world, p) for p in result['vertices']]
    result['normals'] = [a.normal(a.vector(inv_t, n)) for n in result['normals']]
    for surface in result.get('surfaces', []):
        surface['vertices'] = [a.point(world, p) for p in surface['vertices']]
        surface['normals'] = [a.normal(a.vector(inv_t, n)) for n in surface['normals']]
    if a.determinant(world[0]) < 0:
        idx = result['indices']
        result['indices'] = [idx[i+j] for i in range(0, len(idx), 3) for j in (0, 2, 1)]
        for provenance in result.get('provenance', []):
            provenance['corner_ids'][1], provenance['corner_ids'][2] = (
                provenance['corner_ids'][2], provenance['corner_ids'][1])
        for surface in result.get('surfaces', []):
            idx = surface['indices']
            surface['indices'] = [idx[i+j] for i in range(0, len(idx), 3) for j in (0, 2, 1)]
            # render() shares provenance records with the compatibility-level
            # array. Reverse each source triangle exactly once above.
    return result


def triangle_faces(element):
    """Element-local face addresses in the generator's unchanged triangle order."""
    if element['type'] == 'box':
        return [face for face in UV_FACES[:6] for _ in range(2)]
    if element['type'] == 'mesh':
        # Physics and render triangles follow deterministic material-surface
        # order, not source polygon order. Keep diagnostics/picking aligned.
        return [triangle['face_id'] for triangle in render_editable(element['geometry'])['provenance']]
    n = element['geometry']['segments']
    return [f'side/{i}' for i in range(n) for _ in range(2)]+['bottom/-Y']*n+['top/+Y']*n


def inspect(mesh, require_closed=True):
    """Bounded mesh diagnostics; caller has preflighted the document budget."""
    vs, ns, idx = mesh['vertices'], mesh['normals'], mesh['indices']
    errors = []
    if len(vs) != len(ns) or len(idx) % 3:
        return ['invalid_arrays']
    if any(len(p) != 3 or any(not math.isfinite(v) for v in p) for p in vs+ns):
        return ['nonfinite_vertex_or_normal']
    if any(type(i) is not int or not 0 <= i < len(vs) for i in idx):
        return ['invalid_index']
    if any(abs(a.length(n)-1) > 1e-6 for n in ns):
        errors.append('invalid_normal')
    # Primitive coordinates are reused exactly at seams; quantize only numerical
    # transform noise, relative to bounds, never a fixed metre-scale tolerance.
    extent = max((max(p[k] for p in vs)-min(p[k] for p in vs) for k in range(3)), default=1)
    quantum = max(extent*1e-12, 1e-15)
    weld = [tuple(round(v/quantum) for v in p) for p in vs]
    edges, directed = Counter(), Counter()
    for i in range(0, len(idx), 3):
        ids = idx[i:i+3]
        p, q, r = [vs[j] for j in ids]
        cross = a.cross(a.sub(q, p), a.sub(r, p))
        # Relative area, no arbitrary minimum object size in topology checking.
        if a.length(cross) <= a.length(a.sub(q,p))*a.length(a.sub(r,p))*1e-12:
            errors.append('degenerate_triangle')
        elif a.dot(cross, a.add(ns[ids[0]], a.add(ns[ids[1]], ns[ids[2]]))) >= 0:
            errors.append('incorrect_winding')
        for left, right in ((0,1), (1,2), (2,0)):
            edge = (weld[ids[left]], weld[ids[right]])
            edges[tuple(sorted(edge))] += 1
            directed[edge] += 1
    if require_closed and any(count != 2 for count in edges.values()):
        errors.append('open_or_nonmanifold')
    if any(edges[tuple(sorted((u, v)))] == 2 and directed.get((v, u), 0) != count
           for (u, v), count in directed.items()):
        errors.append('inconsistent_topology_orientation')
    return sorted(set(errors))


def diagnostics(doc, worlds):
    issues, parts = [], []
    for element in doc['elements']:
        if element['type'] == 'group':
            continue
        mesh = transformed(element, worlds[element['id']])
        errors = inspect(mesh, require_closed=element['type'] != 'mesh')
        issues.extend(dict(code=code, element_id=element['id'], severity='error') for code in errors)
        parts.append(dict(id=element['id'], name=element.get('name'), mesh=mesh,
                          faces=triangle_faces(element)))
    issues.extend(find_surface_conflicts(parts))
    return dict(triangles=sum(triangle_count(e) for e in doc['elements']),
                parts=len(parts), materials=len(doc['materials']), issues=issues,
                valid=not any(issue['severity'] == 'error' for issue in issues))
