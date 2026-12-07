"""Bounded world-space detection of same-facing coplanar surface overlap."""
import math
import python.modules.modeling.shared.affine as a

MAX_TRIANGLE_PAIR_CHECKS = 250_000
MAX_SURFACE_ISSUES = 256


def _bounds(points):
    return tuple((min(p[k] for p in points), max(p[k] for p in points)) for k in range(3))


def _scale(bounds):
    return max((hi-lo for lo, hi in bounds), default=0.0)


def _tolerance(points, scale):
    magnitude = max((abs(v) for p in points for v in p), default=0.0)
    return max(1e-12, scale*1e-9, math.ulp(magnitude)*32)


def _bounds_overlap(left, right, tolerance):
    return all(a0 <= b1+tolerance and b0 <= a1+tolerance
               for (a0, a1), (b0, b1) in zip(left, right))


def _project(point, dropped):
    return [point[k] for k in range(3) if k != dropped]


def _cross2(o, p, q):
    return (p[0]-o[0])*(q[1]-o[1])-(p[1]-o[1])*(q[0]-o[0])


def _signed_area(points):
    if len(points) < 3:
        return 0.0
    return math.fsum(_cross2(points[0], points[i], points[i+1])
                     for i in range(1, len(points)-1))/2


def _clip(subject, clipper):
    """Sutherland-Hodgman intersection of two projected convex triangles."""
    orientation = 1.0 if _signed_area(clipper) >= 0 else -1.0
    polygon = subject
    for i, start in enumerate(clipper):
        end = clipper[(i+1) % len(clipper)]
        output = []
        if not polygon:
            break
        previous = polygon[-1]
        previous_distance = orientation*_cross2(start, end, previous)
        for current in polygon:
            current_distance = orientation*_cross2(start, end, current)
            # Classify and intersect the same boundary. A tolerance-expanded
            # inside test with a zero-plane intersection extrapolates segments.
            previous_inside = previous_distance >= 0
            current_inside = current_distance >= 0
            if previous_inside != current_inside:
                denominator = previous_distance-current_distance
                if denominator:
                    t = previous_distance/denominator
                    output.append([previous[k]+t*(current[k]-previous[k]) for k in range(2)])
            if current_inside:
                output.append(current)
            previous, previous_distance = current, current_distance
        polygon = output
    return polygon


def _triangle_rows(part):
    vertices, indices = part['mesh']['vertices'], part['mesh']['indices']
    faces = part.get('faces', ())
    rows = []
    for offset in range(0, len(indices), 3):
        points = [vertices[indices[offset+i]] for i in range(3)]
        cross = a.cross(a.sub(points[1], points[0]), a.sub(points[2], points[0]))
        length = a.length(cross)
        if length <= 0:
            continue
        # Godot's outward-facing triangles are clockwise, so cross points inward.
        rows.append(dict(index=offset//3, points=points, normal=[-v/length for v in cross],
                         face=faces[offset//3] if offset//3 < len(faces) else None,
                         bounds=_bounds(points), scale=max(a.length(a.sub(points[i], points[(i+1)%3]))
                                                           for i in range(3))))
    return rows


def _overlap(left, right):
    lp, rp = left['points'], right['points']
    normal = left['normal']
    if a.dot(normal, right['normal']) < 1-1e-10:
        return None
    scale = max(left['scale'], right['scale'])
    tolerance = _tolerance(lp+rp, scale)
    if not _bounds_overlap(left['bounds'], right['bounds'], tolerance):
        return None
    if any(abs(a.dot(normal, a.sub(point, lp[0]))) > tolerance for point in rp):
        return None

    dropped = max(range(3), key=lambda k: abs(normal[k]))
    # Keep clipping/area arithmetic local: absolute-coordinate shoelace terms
    # cancel away small overlaps at otherwise valid million-metre coordinates.
    subject = [_project(a.sub(point, lp[0]), dropped) for point in lp]
    clipper = [_project(a.sub(point, lp[0]), dropped) for point in rp]
    polygon = _clip(subject, clipper)
    projected_area = abs(_signed_area(polygon))
    area = projected_area/abs(normal[dropped])
    if area <= tolerance*max(scale, tolerance):
        return None

    uv = [sum(point[k] for point in polygon)/len(polygon) for k in range(2)]
    axes = [k for k in range(3) if k != dropped]
    point = list(lp[0])
    point[axes[0]] += uv[0]
    point[axes[1]] += uv[1]
    point[dropped] = lp[0][dropped] - sum(normal[axis]*(point[axis]-lp[0][axis])
                                            for axis in axes)/normal[dropped]
    return dict(point=point, normal=normal, overlap_area=area)


def _self_pairs(part):
    """Sweep the longest axis; same source face is one triangulated surface."""
    axis = max(range(3), key=lambda k: part['bounds'][k][1]-part['bounds'][k][0])
    # Conservative wrt the exact classifier, including diagonal triangle edges.
    scale = max(t['scale'] for t in part['triangles'])
    tolerance = _tolerance([list(p) for p in zip(*part['bounds'])], scale)
    active = []
    for right in sorted(part['triangles'], key=lambda t: (t['bounds'][axis][0], t['index'])):
        if right['face'] is None:
            continue
        low = right['bounds'][axis][0]-tolerance
        active = [left for left in active if left['bounds'][axis][1] >= low]
        for left in active:
            if left['face'] != right['face']:
                yield left, right
        active.append(right)


def _issue(left, right, ltri, rtri, witness):
    labels = {key:tri['face'] for key,tri in (('face',ltri),('other_face',rtri))
              if tri['face'] is not None}
    if labels:
        labels['face_space'] = 'element'
    hint = ('Overlapping coplanar surfaces detected; no repair was applied. '
            'Changing texture alone does not resolve depth overlap.')
    if left['id'] == right['id']:
        hint += ' Different face layers in the same mesh: separate authored layers or remove hidden overlaps; moving the entire mesh cannot fix its own faces.'
    return dict(code='coplanar_surface_overlap', severity='warning',
        element_id=left['id'], name=left['name'], triangle=ltri['index'],
        other_element_id=right['id'], other_name=right['name'], other_triangle=rtri['index'],
        repair_applied=False, coordinate_space='world', hint=hint, **labels, **witness)


def find(parts, pair_limit=MAX_TRIANGLE_PAIR_CHECKS, issue_limit=MAX_SURFACE_ISSUES):
    """One witness per source-face pair within a mesh, then per distinct part pair."""
    prepared = []
    for part in sorted(parts, key=lambda row: row['id']):
        triangles = _triangle_rows(part)
        if triangles:
            points = part['mesh']['vertices']
            bounds = _bounds(points)
            prepared.append(dict(id=part['id'], name=part.get('name') or part['id'],
                                 bounds=bounds, triangles=triangles))

    issues, checks = [], 0
    for part in prepared:
        found = set()
        for left, right in _self_pairs(part):
            pair = tuple(sorted((left['face'],right['face'])))
            if pair in found:
                continue
            checks += 1
            if checks > pair_limit:
                issues.append(dict(code='surface_analysis_incomplete', severity='error',
                                   reason='comparison_limit', checked_pairs=pair_limit))
                return issues
            witness = _overlap(left,right)
            if witness is not None:
                if len(issues) >= issue_limit:
                    issues.append(dict(code='surface_analysis_incomplete', severity='error',
                                      reason='issue_limit', issue_limit=issue_limit, checked_pairs=checks))
                    return issues
                issues.append(_issue(part,part,left,right,witness))
                found.add(pair)
    for i, left in enumerate(prepared):
        for right in prepared[i+1:]:
            pair_scale = max(_scale(left['bounds']), _scale(right['bounds']))
            magnitude = max(abs(v) for bounds in (left['bounds'], right['bounds'])
                            for pair in bounds for v in pair)
            tolerance = max(1e-12, pair_scale*1e-9, math.ulp(magnitude)*32)
            if not _bounds_overlap(left['bounds'], right['bounds'], tolerance):
                continue
            witness = None
            for ltri in left['triangles']:
                for rtri in right['triangles']:
                    checks += 1
                    if checks > pair_limit:
                        issues.append(dict(code='surface_analysis_incomplete', severity='error',
                                             reason='comparison_limit',
                                              checked_pairs=pair_limit))
                        return issues
                    if not _bounds_overlap(ltri['bounds'], rtri['bounds'], tolerance):
                        continue
                    witness = _overlap(ltri, rtri)
                    if witness is not None:
                        if len(issues) >= issue_limit:
                            issues.append(dict(code='surface_analysis_incomplete', severity='error',
                                reason='issue_limit', issue_limit=issue_limit,
                                checked_pairs=checks))
                            return issues
                        issues.append(_issue(left,right,ltri,rtri,witness))
                        break
                if witness is not None:
                    break
    return issues
