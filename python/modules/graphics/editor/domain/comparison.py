"""One detached batch baseline and exact differences, not history or quality scores."""
import copy
from python.kernel.errors import AppError
from .document import packed, decode_pixels
from .raster import composite


def owners(state):
    return {at: role for role, area in state['regions'].items() for at in area}


def changed(before, after):
    return {at for at in before.keys() | after.keys() if before.get(at) != after.get(at)}


def snapshot(before, after):
    doc = before['document']
    return dict(from_revision=doc['revision'], to_revision=after['document']['revision'],
                phase=before['phase'], width=doc['width'], height=doc['height'],
                rgba=packed(composite(doc)), regions=copy.deepcopy(before['regions']))


def pair(state, base):
    doc = state['document']
    if (isinstance(base, dict) and base['to_revision'] == doc['revision'] and base['phase'] == state['phase']
            and (base['width'], base['height']) == (doc['width'], doc['height'])):
        return {key: base[key] for key in ('from_revision', 'to_revision', 'phase')}
    return None


def geometry(area, width):
    ordered = sorted(area); runs = []
    for at in ordered:
        y, x = divmod(at, width)
        if runs and runs[-1][0] == y and runs[-1][2]+1 == x:
            runs[-1][2] = x
        else:
            runs.append([y, x, x])
    bounds = ([min(at % width for at in ordered), min(at//width for at in ordered),
               max(at % width for at in ordered)+1, max(at//width for at in ordered)+1] if ordered else None)
    return bounds, runs


def compare(state, base, revision):
    available = pair(state, base)
    if not available:
        raise AppError('unavailable', 'No current latest-batch comparison is available.',
            hint='Read the draft with a fresh request_id. Comparison starts after a successful batch and clears on stage transitions; it is not arbitrary history.',
            details=dict(reason='comparison_unavailable', current_revision=state['document']['revision'], draft_unchanged=True))
    if revision != available['from_revision']:
        raise AppError('stale_plan', 'Comparison baseline is not the latest successful batch.',
            hint='Read comparison_pair with a fresh draft_read request_id and use its from_revision; do not repaint or renew consent.',
            details=dict(reason='comparison_revision_mismatch', **available, current_revision=available['to_revision'], draft_unchanged=True))
    doc = state['document']; width, height = doc['width'], doc['height']
    before = decode_pixels(base['rgba'], width, height); after = composite(doc)
    visual = {at for at in range(width*height) if before[at*4:at*4+4] != after[at*4:at*4+4]}
    region = changed(owners(base), owners(state))
    report = dict(available, presentation_only=True)
    for name, area in (('visual', visual), ('region', region)):
        bounds, runs = geometry(area, width)
        report.update({name+'_changed_pixels': len(area), name+'_changed_bounds': bounds, name+'_changed_runs': runs})
    return report, before, visual, region
