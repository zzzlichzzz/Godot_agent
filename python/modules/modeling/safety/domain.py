"""Qualification orchestration. No disk, renderer, providers, or source effects."""
from fractions import Fraction as F
from itertools import combinations
import math
from python.kernel.errors import AppError
from .geometry import (bbox_distance_sq, convex_boundary, coplanar, distance_sq,
                       dot, opposed_after_bake, overlap_area, point, reported_normal, sub, triangles)
from .motion import declaration, midpoint_pose, prism_robust, sweep_envelope
from .profile import Budget, CLEARANCE, Exhausted, PROFILE
from .report import Report, digest, stable


def load_meshes(core, doc, budget):
    budget.take('elements', len(doc['elements']))
    budget.take('poses')
    ids = sorted(e['id'] for e in doc['elements'] if e['type'] != 'group')
    result = {}
    for element_id in ids:
        if budget.used['max_triangles'] >= budget.limits['max_triangles']:
            raise Exhausted('max_triangles')
        # A count is not a mesher memory/CPU cap. Request one public part to
        # bound batch overshoot without duplicating the core's geometry rules.
        for mesh in core.meshes(doc, [element_id])['meshes']:
            budget.take('triangles', len(mesh['indices'])//3)
            result[mesh['id']] = mesh
    if sorted(result) != ids:
        raise ValueError('incomplete core mesh coverage')
    return result


def check_profile(doc, meshes, report):
    vertices = [point(p) for key in sorted(meshes) for p in meshes[key]['vertices']]
    if not vertices:
        report.reason('empty_geometry')
        return None
    center = tuple((min(p[k] for p in vertices)+max(p[k] for p in vertices))/2 for k in range(3))
    report.data['model_center_world'] = [float(v) for v in center]
    if any(max(abs(v) for v in p) > 100 for p in vertices):
        report.reason('world_coordinate_out_of_profile')
    if any(dot(sub(p, center), sub(p, center)) > 4 for p in vertices):
        report.reason('model_radius_out_of_profile')
    for material in doc['materials']:
        if material['color'][3] != 1 or set(material)-{'id', 'name', 'color', 'metallic', 'roughness'}:
            report.reason('unsupported_material', material=material['id'])
    return center


def checked_triangles(meshes, report, budget):
    result = {}
    for key in sorted(meshes):
        rows = triangles(meshes[key])
        for prefix, candidates in (('source_', rows), ('binary32_', triangles(meshes[key], rounded=True))):
            failure = convex_boundary(candidates, budget)
            if failure:
                report.reason(prefix+failure, element=key)
        result[key] = rows
    return result


def issue(a, b, distance, code, interval):
    row = dict(code=code, pair=[a.owner, b.owner], triangles=[a.index, b.index],
        normals_world=[reported_normal(a), reported_normal(b)],
        triangle_centers_world=[[float(sum(p[k] for p in t.points)/3) for k in range(3)] for t in (a, b)],
        distance_m=math.sqrt(float(distance)), required_clearance_m=float(CLEARANCE),
        predicate='exact_binary_rational', repair_applied=False)
    if interval is not None:
        row['interval_deg'] = [float(v) for v in interval]
        row['midpoint_clearance_unresolved'] = distance <= CLEARANCE**2
    return row


def inspect_pairs(rows, budget, tube=F(0), moving=frozenset(), interval=None, sink=None):
    """AABB is only a lower bound. Every unresolved pair uses exact geometry."""
    found, count, midpoint_unresolved = [], 0, False
    for left, right in combinations(sorted(rows), 2):
        margin = CLEARANCE + tube*((left in moving)+(right in moving))
        threshold = margin**2
        for a in rows[left]:
            for b in rows[right]:
                budget.take('pairs')
                if bbox_distance_sq(a, b) > threshold:
                    continue
                plane = coplanar(a, b)
                static = interval is None or (left not in moving and right not in moving)
                if static and plane and dot(a.normal, b.normal) < 0 and opposed_after_bake(a, b):
                    continue  # disjoint front half-spaces, not a whole-joint exemption
                distance = distance_sq(a, b)
                if distance > threshold:
                    continue
                unsafe = static and plane and dot(a.normal, b.normal) > 0 and overlap_area(a, b) > 0
                code = 'same_facing_overlap' if unsafe else ('contact_unresolved' if distance == 0 else 'clearance_unresolved')
                row = issue(a, b, distance, code, interval)
                midpoint_unresolved |= row.get('midpoint_clearance_unresolved', False)
                count += 1
                if sink is not None:
                    sink.finding(row, unsafe=unsafe)
                elif len(found) <= budget.limits['max_findings']:
                    found.append(row)
    return found, count, midpoint_unresolved


def continuous(core, doc, meshes, hinge, report, budget):
    coverage = report.data['coverage']
    coverage.update(method='closed_interval_displacement_bounds', range_deg=[float(hinge.low), float(hinge.high)])
    stack, last, count = [(hinge.low, hinge.high)], [], 0
    try:
        while stack:
            low, high = stack.pop()
            budget.take('intervals')
            budget.take('poses')
            posed, tube = midpoint_pose(core, doc, meshes, hinge, low, high)
            # The prism invariant proves the full ideal sweep. These checks also
            # refuse a core midpoint that does not preserve its promised topology.
            rows = checked_triangles(posed, report, budget)
            if report.unknown:
                return
            last, count, midpoint_unresolved = inspect_pairs(rows, budget, tube, hinge.moving, (low, high))
            if not count:
                coverage['certified_intervals'] += 1
                continue
            if low == high or midpoint_unresolved:
                coverage.update(pending_intervals=len(stack)+1,
                    unresolved_interval_deg=[float(low), float(high)],
                    refusal_pose_deg=float((low+high)/2))
                report.unresolved_findings(last, count)
                return
            midpoint = (low+high)/2
            stack.extend(((midpoint, high), (low, midpoint)))
    except Exhausted:
        report.unresolved_findings(last, count)
        coverage['pending_intervals'] = len(stack)+1
        raise


def canonical_motions(doc, motions):
    """Bound the request envelope before serialization; never walk interiors.

    Frame and sweep validation remain in declaration(). Group IDs are selected
    from the validated source, not copied from an unbounded caller string.
    """
    if motions is None:
        return []
    if type(motions) not in (list, tuple) or len(motions) > 1:
        raise ValueError('unsupported motion envelope')
    if not motions:
        return []
    row = motions[0]
    keys = ('group', 'axis', 'min_deg', 'max_deg')
    if type(row) is not dict or len(row) != len(keys) or set(row) != set(keys):
        raise ValueError('unsupported motion fields')
    if type(row['group']) is not str or type(row['axis']) is not str or row['axis'] not in ('x', 'y', 'z'):
        raise ValueError('unsupported motion identifiers')
    for key in ('min_deg', 'max_deg'):
        value = row[key]
        # Compare range before isfinite: conversion of a huge JSON integer to
        # binary64 can overflow. Booleans are not angular scalars.
        if type(value) not in (int, float) or not -360 <= value <= 360 or not math.isfinite(value):
            raise ValueError('unsupported motion angle')
    if row['min_deg'] > row['max_deg']:
        raise ValueError('reversed motion range')
    group = next((e['id'] for e in doc['elements']
                  if e['type'] == 'group' and e['id'] == row['group']), None)
    if group is None:
        raise ValueError('unsupported motion group')
    return [dict(group=group, axis=row['axis'], min_deg=row['min_deg'], max_deg=row['max_deg'])]


def qualify(core, document, motions=None, profile=PROFILE, budgets=None):
    try:
        budget = Budget(budgets)
    except ValueError:
        report = Report(Budget())
        report.reason('invalid_budgets')
        return report.finish()
    report = Report(budget)
    try:
        doc = core.validate(document)
        source = core.serialize(doc)
        report.data.update(document_valid=True, source_digest=digest(source))
    except (AppError, TypeError, ValueError, OverflowError):
        report.data['document_valid'] = False
        report.reason('invalid_document')
        return report.finish()
    if type(profile) is not str or profile != PROFILE:
        report.reason('unknown_profile')
        return report.finish()
    try:
        motions = canonical_motions(doc, motions)
        report.data['request_digest'] = digest(stable(dict(source=report.data['source_digest'], profile=profile, motions=motions)))
    except (RecursionError, ValueError, TypeError, OverflowError):
        report.reason('unsupported_motion')
        return report.finish()
    if any(element['type'] == 'mesh' for element in doc['elements']):
        report.reason('unsupported_editable_mesh')
        return report.finish()
    try:
        meshes = load_meshes(core, doc, budget)
        center = check_profile(doc, meshes, report)
        if report.unknown:
            return report.finish()
        rows = checked_triangles(meshes, report, budget)
        if report.unknown:
            return report.finish()
        inspect_pairs(rows, budget, sink=report)
        if report.unknown or report.unsafe:
            return report.finish()
        if motions:
            hinge, failure = declaration(core, doc, motions, meshes)
            if failure:
                report.reason(failure)
                return report.finish()
            radius, coordinate = sweep_envelope(hinge, center)
            if radius > 2:
                report.reason('swept_model_radius_out_of_profile')
            if coordinate > 100:
                report.reason('swept_world_coordinate_out_of_profile')
            if any(not prism_robust(rows[key], hinge.unit) for key in hinge.moving):
                report.reason('unsupported_motion_geometry')
            if not report.unknown:
                continuous(core, doc, meshes, hinge, report, budget)
    except Exhausted as exc:
        report.reason('analysis_budget_exhausted', budget=exc.budget)
    except (AppError, ValueError, TypeError, OverflowError):
        report.reason('core_geometry_unavailable')
    return report.finish()
