"""Pure validation of finite triangle-render arrays and their edge topology."""
import math
from collections import Counter


def inspect(mesh, require_closed=True):
    vertices, normals, indices = mesh['vertices'], mesh['normals'], mesh['indices']
    errors = []
    if len(vertices) != len(normals) or len(indices) % 3:
        return ['invalid_arrays']
    if any(len(p) != 3 or any(not math.isfinite(v) for v in p) for p in vertices+normals):
        return ['nonfinite_vertex_or_normal']
    if any(type(index) is not int or not 0 <= index < len(vertices) for index in indices):
        return ['invalid_index']
    if any(abs(math.sqrt(sum(v*v for v in n))-1) > 1e-6 for n in normals):
        errors.append('invalid_normal')
    extent = max((max(p[k] for p in vertices)-min(p[k] for p in vertices)
                  for k in range(3)), default=1)
    quantum = max(extent*1e-12, 1e-15)
    weld = [tuple(round(v/quantum) for v in point) for point in vertices]
    edges, directed = Counter(), Counter()
    for i in range(0, len(indices), 3):
        ids = indices[i:i+3]
        p, q, r = [vertices[j] for j in ids]
        u, v = [q[k]-p[k] for k in range(3)], [r[k]-p[k] for k in range(3)]
        cross = [u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]]
        length = lambda value: math.sqrt(sum(item*item for item in value))
        normal = [sum(normals[index][k] for index in ids) for k in range(3)]
        if length(cross) <= length(u)*length(v)*1e-12:
            errors.append('degenerate_triangle')
        elif sum(cross[k]*normal[k] for k in range(3)) >= 0:
            errors.append('incorrect_winding')
        for left, right in ((0,1), (1,2), (2,0)):
            edge = (weld[ids[left]], weld[ids[right]])
            edges[tuple(sorted(edge))] += 1
            directed[edge] += 1
    if require_closed and any(count != 2 for count in edges.values()):
        errors.append('open_or_nonmanifold')
    if any(edges[tuple(sorted((u,v)))] == 2 and directed.get((v,u),0) != count
           for (u,v), count in directed.items()):
        errors.append('inconsistent_topology_orientation')
    return sorted(set(errors))
