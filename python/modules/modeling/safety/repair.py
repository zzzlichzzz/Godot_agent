"""Source-bound explicit repair proposals. No apply, priority or automatic choice."""
from python.kernel.errors import AppError
from .domain import qualify
from .geometry import cross, dot, mul, norm_up, point, triangles
from .profile import CLEARANCE, PROFILE
from .report import digest


def unavailable(reason):
    return dict(status='unavailable', reason=reason, repair_applied=False, operations=[])


def volume(mesh):
    # Closed convex meshes have already passed the fresh qualification checks.
    return abs(sum(dot(a, cross(b, c)) for a, b, c in (r.points for r in triangles(mesh))))/6


def propose(core, document, report, selected, reference, finding_index=0):
    if not isinstance(selected, str) or not isinstance(reference, str) or selected == reference:
        return unavailable('explicit_distinct_selection_required')
    if not isinstance(report, dict) or type(finding_index) is not int or finding_index < 0:
        return unavailable('invalid_evidence')
    try:
        doc = core.validate(document)
        source = digest(core.serialize(doc))
        if source != report.get('source_digest'):
            return unavailable('stale_source')
        if report.get('profile') != PROFILE or report.get('qualification') not in ('unsafe', 'unverified'):
            return unavailable('unsupported_evidence')
        findings = report.get('findings', [])
        if not isinstance(findings, list) or finding_index >= len(findings):
            return unavailable('invalid_evidence')
        addressed = findings[finding_index]
        if not isinstance(addressed, dict) or 'interval_deg' in addressed:
            return unavailable('static_address_required')
        fresh = qualify(core, doc, budgets={'max_findings': 64, 'max_report_bytes': 65536})
        if addressed not in fresh['findings']:
            return unavailable('unmatched_finding')
        if set(addressed['pair']) != {selected, reference}:
            return unavailable('selection_not_addressed')
        chosen = next((e for e in doc['elements'] if e['id'] == selected), None)
        if chosen is None or chosen['type'] == 'group' or chosen['locked']:
            return unavailable('selected_part_unavailable')
        meshes = {m['id']: m for m in core.meshes(doc, [selected, reference])['meshes']}
        if volume(meshes[selected]) >= volume(meshes[reference]):
            return unavailable('selection_must_be_smaller')
        index = addressed['triangles'][addressed['pair'].index(reference)]
        normal = triangles(meshes[reference])[index].normal
        selected_projection = min(dot(point(p), normal) for p in meshes[selected]['vertices'])
        reference_projection = max(dot(point(p), normal) for p in meshes[reference]['vertices'])
        # Move the entire selected bound beyond the entire reference bound.
        # Two derived gaps are deliberately reserved for this *candidate*; the
        # ordinary transform's actual bytes still require preview and reanalysis.
        advance = reference_projection-selected_projection+2*CLEARANCE*norm_up(normal)
        if advance <= 0:
            return unavailable('no_positive_candidate')
        delta = [float(v) for v in mul(normal, advance/dot(normal, normal))]
        return dict(status='proposed', source_digest=source, repair_applied=False,
            selected=selected, reference=reference, finding_index=finding_index,
            operations=[dict(op='transform', ids=[selected], kind='translate', space='world', value=delta)],
            candidate_clearance_m=float(2*CLEARANCE),
            guarantee='candidate_only_not_a_qualified_repair',
            requires_preview_undo_and_requalification=True)
    except (AppError, TypeError, ValueError, OverflowError, KeyError, IndexError):
        return unavailable('invalid_evidence')
