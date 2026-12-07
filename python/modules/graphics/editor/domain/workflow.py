"""Detached staged artwork transitions. No authority, transport, paths or IO."""
import copy
from hashlib import sha256
from python.kernel.errors import AppError
from .document import validate, identifier, text, integer, color, decode_pixels, packed
from .operations import apply_batch
from .raster import composite
from .comparison import owners, changed

PHASES = ('silhouette', 'flats', 'shading', 'details', 'ready')
KINDS = ('silhouette', 'flats', 'shadow', 'light', 'details')


def fail(message): raise AppError('invalid_input', message)


def begin(document, roles, brief, light, edit=None):
    doc = validate(document)
    if doc['width'] > 128 or doc['height'] > 64: fail('AI drawing supports width 1..128 and height 1..64; no portrait extension.')
    if len(doc['layers']) > 11: fail('Reserve five layers for the staged drawing.')
    text(brief, 160)
    if len(brief) > 160 or light not in ('top_left', 'top_right', 'front', 'none'): fail('Invalid brief/light direction.')
    if not isinstance(roles, dict) or not 1 <= len(roles) <= 16: fail('Use 1–16 named material roles.')
    for role, ramp in roles.items():
        identifier(role)
        if not isinstance(ramp, list) or len(ramp) != 3: fail('Each role needs shadow/base/light.')
        for rgba in ramp:
            color(rgba)
            if rgba[3] != 255: fail('AI palette ramps require opaque colors.')
    existing = {layer['id'] for layer in doc['layers']}
    prefix = next('ai'+str(n)+'_' for n in range(1, 17) if all('ai'+str(n)+'_'+k not in existing for k in KINDS))
    layers = {k: prefix+k for k in KINDS}
    empty = packed(bytes(doc['width']*doc['height']*4))
    for kind in KINDS:
        doc['layers'].append(dict(id=layers[kind], name='AI · '+kind, kind='raster', visible=True,
                                  opacity=255, pixels=empty, generator=None))
    for ramp in roles.values():
        for rgba in ramp:
            if rgba not in doc['palette']: doc['palette'].append(copy.deepcopy(rgba))
    state = dict(document=validate(doc), phase='silhouette', layers=layers, roles=copy.deepcopy(roles),
                 regions={}, brief=brief, light=light)
    if edit is not None:
        if not isinstance(edit, dict) or set(edit) != {'editable_runs', 'feedback'}:
            fail('Use editable_runs and feedback for a bounded correction.')
        text(edit['feedback'], 2048)
        runs = edit['editable_runs']
        if not isinstance(runs, list) or not 1 <= len(runs) <= 256: fail('Use 1–256 editable runs.')
        positions(state, runs)
        state['edit'] = dict(copy.deepcopy(edit), baseline_rgba=packed(composite(doc)))
    return state


def layer(state, kind):
    return next(row for row in state['document']['layers'] if row['id'] == state['layers'][kind])


def pixels(state, kind):
    doc = state['document']
    return bytearray(decode_pixels(layer(state, kind)['pixels'], doc['width'], doc['height']))


def positions(state, runs):
    doc = state['document']; width, height = doc['width'], doc['height']
    if not isinstance(runs, list) or not 1 <= len(runs) <= 4096: fail('Use 1–4096 [y,x0,x1] inclusive runs.')
    selected = set()
    for run in runs:
        if not isinstance(run, list) or len(run) != 3: fail('Invalid region run.')
        y, x0, x1 = run
        integer(y, 0, height-1, 'y'); integer(x0, 0, width-1, 'x0'); integer(x1, x0, width-1, 'x1')
        selected.update(y*width+x for x in range(x0, x1+1))
    return selected


def mask(state):
    raw = pixels(state, 'silhouette')
    return {i//4 for i in range(3, len(raw), 4) if raw[i]}


def differences(before, after):
    return [at for at in range(len(before)//4) if before[4*at:4*at+4] != after[4*at:4*at+4]]


def bounds(selected, width):
    return ([min(at % width for at in selected), min(at//width for at in selected),
             max(at % width for at in selected)+1, max(at//width for at in selected)+1] if selected else None)


def edit_report(state):
    """Exact rendered-RGBA invariant; feedback is inert data, never authority."""
    edit = state['edit']; doc = state['document']; w, h = doc['width'], doc['height']
    baseline = decode_pixels(edit['baseline_rgba'], w, h)
    current = composite(doc); allowed = positions(state, edit['editable_runs'])
    changed = differences(baseline, current); escaped = [at for at in changed if at not in allowed]
    if escaped:
        raise AppError('denied', 'Correction changes protected pixels; keep the frozen editable_runs or start a new approved draft.',
            hint='The batch was not applied. Narrow its rendered effect to editable_runs; read the draft before retrying with a new request_id. A wider area needs separate approval.',
            details=dict(reason='protected_pixels_changed', protected_change_count=len(escaped),
                         protected_change_bounds=bounds(escaped, w),
                         protected_change_sample=[[at % w, at//w] for at in escaped[:16]],
                         sample_truncated=len(escaped) > 16, atomic=True))
    return dict(editable_runs=copy.deepcopy(edit['editable_runs']), feedback=edit['feedback'],
                baseline_rgba_sha256=sha256(baseline).hexdigest(), editable_pixels=len(allowed),
                 protected_pixels=w*h-len(allowed), changed_pixels=len(changed), changed_bounds=bounds(changed, w),
                 changed_sample=[dict(at=[at % w, at//w], before=list(baseline[4*at:4*at+4]),
                                      after=list(current[4*at:4*at+4])) for at in changed[:16]],
                 changed_sample_truncated=len(changed) > 16,
                  protected_pixels_unchanged=True)


def region_failure(state, selected, reason, prefix, message, hint):
    width = state['document']['width']; ordered = sorted(selected)
    raise AppError('invalid_input', message, hint=hint,
        details=dict(reason=reason, **{prefix+'_count': len(ordered),
                     prefix+'_bounds': bounds(ordered, width),
                     prefix+'_sample': [[at % width, at//width] for at in ordered[:16]]},
                     sample_truncated=len(ordered) > 16, atomic=True))


def render_regions(state):
    raw = bytearray(len(pixels(state, 'flats')))
    for name, area in state['regions'].items():
        for at in area: raw[4*at:4*at+4] = bytes(state['roles'][name][1])
    layer(state, 'flats')['pixels'] = packed(raw)


def move_silhouette(state, operation):
    """Move a selection simultaneously; never sample, clip or target source layers."""
    if set(operation) != {'op', 'runs', 'dx', 'dy'}:
        fail('Use only op,runs,dx,dy for silhouette_move.')
    if state['phase'] != 'silhouette': fail('Move private silhouette pixels during silhouette only.')
    runs = operation['runs']
    if not isinstance(runs, list) or not 1 <= len(runs) <= 256: fail('Use 1–256 selected runs.')
    selected = positions(state, runs); doc = state['document']; width, height = doc['width'], doc['height']
    dx = integer(operation['dx'], 1-width, width-1, 'dx')
    dy = integer(operation['dy'], 1-height, height-1, 'dy')
    opaque = mask(state); missing = selected-opaque
    if missing:
        region_failure(state, missing, 'silhouette_move_source_empty', 'affected',
            'Select only opaque pixels in the private silhouette.',
            'Read and preview the saved silhouette. Source layers and empty cells cannot be moved; correct runs and retry with a fresh request_id.')
    outside = {at for at in selected if not (0 <= at % width+dx < width and 0 <= at//width+dy < height)}
    if outside:
        region_failure(state, outside, 'silhouette_move_out_of_bounds', 'affected',
            'The selected move escapes the canvas; pixels are never clipped or wrapped.',
            'Affected samples name source cells whose destinations escape. Choose an in-bounds offset and retry with a fresh request_id.')
    targets = {at: (at//width+dy)*width+at % width+dx for at in selected}
    occupied = (set(targets.values())-selected) & opaque
    if occupied:
        region_failure(state, occupied, 'silhouette_move_destination_occupied', 'affected',
            'The move would overwrite unselected private silhouette pixels.',
            'The batch was not applied. Narrow or reposition the selection; deliberately clear or include a conflicting draft pixel only within existing authority.')
    raw = pixels(state, 'silhouette'); before = bytes(raw)
    for at in selected: raw[4*at:4*at+4] = bytes(4)
    for source, target in targets.items(): raw[4*target:4*target+4] = before[4*source:4*source+4]
    layer(state, 'silhouette')['pixels'] = packed(raw)


def expand_silhouette(state, operation):
    """Add empty private silhouette cells and ownership without resetting flats."""
    if set(operation) != {'op', 'role', 'runs'}: fail('Use only op,role,runs for silhouette_expand.')
    if state['phase'] != 'flats': fail('Expand the private silhouette during flats only.')
    role = operation['role']
    if not isinstance(role, str) or role not in state['roles']: fail('Unknown palette role.')
    runs = operation['runs']
    if not isinstance(runs, list) or not 1 <= len(runs) <= 256: fail('Use 1–256 selected runs.')
    selected = positions(state, runs); occupied = selected & mask(state)
    if occupied:
        region_failure(state, occupied, 'silhouette_expand_occupied', 'affected',
            'Expansion requires empty cells in the private silhouette; existing coverage cannot be overwritten.',
            'Read the unchanged silhouette and masks at the saved revision. Select only empty cells and retry with a fresh request_id; use region_transfer for existing ownership, not expansion. Do not expand approval.')
    raw = pixels(state, 'silhouette'); rgba = bytes(state['roles'][role][1])
    for at in selected: raw[4*at:4*at+4] = rgba
    layer(state, 'silhouette')['pixels'] = packed(raw)
    state['regions'][role] = sorted(set(state['regions'].get(role, [])) | selected)
    render_regions(state)


def region_transfer(state, operation):
    if set(operation) != {'op', 'from_role', 'to_role', 'runs'}:
        fail('Use only op,from_role,to_role,runs for region_transfer.')
    if state['phase'] != 'flats': fail('Transfer region ownership during flats only.')
    source, target = operation['from_role'], operation['to_role']
    if any(not isinstance(role, str) or role not in state['roles'] or role not in state['regions']
           for role in (source, target)) or source == target:
        fail('Transfer between two distinct declared, already assigned roles.')
    selected = positions(state, operation['runs'])
    unmatched = selected-set(state['regions'][source])
    if unmatched:
        region_failure(state, unmatched, 'region_transfer_source_mismatch', 'unmatched',
            'Every transferred pixel must belong to from_role.',
            'The batch was not applied. Read current masks with draft_read query.include_region_runs=true and a fresh request_id; narrow runs to from_role, then retry at that revision with a new request_id. Do not expand approval.')
    state['regions'][source] = sorted(set(state['regions'][source])-selected)
    state['regions'][target] = sorted(set(state['regions'][target])|selected)
    render_regions(state)


def region(state, operation):
    expected = {'op', 'role', 'runs'} | ({'tone'} if operation['op'] == 'shade' else set())
    if set(operation) != expected: fail('Unknown or missing region/shading fields.')
    role = operation.get('role')
    if not isinstance(role, str) or role not in state['roles']: fail('Unknown palette role.')
    selected = positions(state, operation['runs'])
    silhouette = mask(state)
    if not selected <= silhouette: fail('Region/shading escapes the silhouette mask.')
    if operation['op'] == 'region':
        if state['phase'] != 'flats' or set(operation) != {'op', 'role', 'runs'}: fail('Define regions during flats only.')
        others = set().union(*(set(v) for k, v in state['regions'].items() if k != role))
        if selected & others:
            region_failure(state, selected & others, 'region_overlap', 'overlap', 'Named regions must not overlap.',
                'The batch was not applied. Read current masks with draft_read query.include_region_runs=true and a fresh request_id. For selected owned pixels use region_transfer between assigned roles, or replace complete masks donor first; retry at the read revision with a new request_id.')
        state['regions'][role] = sorted(selected)
        render_regions(state)
    else:
        if state['phase'] != 'shading' or set(operation) != {'op', 'role', 'tone', 'runs'}: fail('Shade during shading only.')
        tone = operation['tone']
        if tone not in ('shadow', 'light') or not selected <= set(state['regions'].get(role, [])):
            fail('Shade must stay inside its named region.')
        raw = pixels(state, tone); rgba = state['roles'][role][0 if tone == 'shadow' else 2]
        for at in selected: raw[4*at:4*at+4] = bytes(rgba)
        layer(state, tone)['pixels'] = packed(raw)


def local_report(before, after, allowed):
    """Net private-layer, ownership and rendered effect may only narrow authority."""
    doc = after['document']; width = doc['width']
    touched = set(differences(composite(before['document']), composite(doc)))
    for kind in KINDS:
        touched.update(differences(pixels(before, kind), pixels(after, kind)))
    touched.update(changed(owners(before), owners(after)))
    escaped = sorted(touched-allowed)
    if escaped:
        raise AppError('denied', 'Batch changes pixels or ownership outside its local editable_runs.',
            hint='The whole batch was refused. Read the saved draft and narrow the operations to this local mask; retry with a fresh request_id. This guard cannot expand permanent approval.',
            details=dict(reason='local_edit_escaped', outside_count=len(escaped), outside_bounds=bounds(escaped, width),
                         outside_sample=[[at % width, at//width] for at in escaped[:16]],
                         sample_truncated=len(escaped) > 16, atomic=True))
    return dict(editable_pixels=len(allowed), protected_pixels=width*doc['height']-len(allowed),
                protected_pixels_unchanged=True, protected_draft_pixels_unchanged=True, protected_ownership_unchanged=True)


def change(state, operations, *, editable_runs=None):
    result = copy.deepcopy(state); cleared = 0
    allowed = None
    if editable_runs is not None:
        if not isinstance(editable_runs, list) or not 1 <= len(editable_runs) <= 256: fail('Use 1–256 local editable runs.')
        allowed = positions(state, editable_runs)
    if not isinstance(operations, list) or not 1 <= len(operations) <= 128: fail('Use 1–128 drawing operations.')
    for operation in operations:
        if not isinstance(operation, dict): fail('Drawing operation must be an object.')
        kind = operation.get('op')
        if kind == 'silhouette_expand': expand_silhouette(result, operation); continue
        if kind == 'silhouette_move': move_silhouette(result, operation); continue
        if kind == 'region_transfer': region_transfer(result, operation); continue
        if kind in ('region', 'shade'): region(result, operation); continue
        phase = result['phase']
        if phase not in ('silhouette', 'details') or kind not in ('paint', 'rectangle', 'ellipse', 'fill', 'clear'):
            fail('Use silhouette/details pixel tools, flats regions or shading ramps.')
        if 'layer' in operation: fail('Workflow owns layer destinations; foreign layer targeting is forbidden.')
        rgba = operation.get('color')
        if rgba is not None:
            color(rgba)
            if rgba[3] != 255: fail('Use clear to erase; drawing colors are opaque.')
            if phase == 'details' and rgba not in [c for ramp in result['roles'].values() for c in ramp]:
                fail('Details must use the approved role palette.')
        before_clear = pixels(result, phase) if kind == 'clear' else None
        result['document'] = apply_batch(result['document'], [dict(operation, layer=result['layers'][phase])])
        if before_clear is not None:
            after_clear = pixels(result, phase)
            cleared += sum(bool(before_clear[at]) and not after_clear[at] for at in range(3, len(before_clear), 4))
        if phase == 'details':
            silhouette = mask(result); raw = pixels(result, phase)
            for at in range(len(raw)//4):
                if at not in silhouette: raw[at*4:at*4+4] = bytes(4)
            layer(result, phase)['pixels'] = packed(raw)
    result['document']['revision'] += 1
    validate(result['document'])
    if 'edit' in result: edit_report(result)
    visual = len(differences(composite(state['document']), composite(result['document'])))
    result['last_effect'] = dict(revision=result['document']['revision'], visual_changed_pixels=visual,
        draft_changed_pixels=sum(len(differences(pixels(state, kind), pixels(result, kind))) for kind in KINDS),
        cleared_draft_pixels=cleared, source_layers_unchanged=True, source_erasure_supported=False,
        warnings=['clear_has_no_visible_effect'] if not visual and all(op['op'] == 'clear' for op in operations) else [])
    if any(op['op'] in ('region_transfer', 'silhouette_expand') for op in operations):
        result['last_effect']['region_changed_pixels'] = len(changed(owners(state), owners(result)))
    if allowed is not None: result['last_effect']['local_edit'] = local_report(state, result, allowed)
    return result


def runs_by_role(state):
    """Detached canonical geometry from private masks, never inferred from colors."""
    width = state['document']['width']; result = {}
    for role, area in state['regions'].items():
        runs = []
        for at in sorted(set(area)):
            y, x = divmod(at, width)
            if runs and runs[-1][0] == y and runs[-1][2]+1 == x:
                runs[-1][2] = x
            else:
                runs.append([y, x, x])
        result[role] = runs
    return result


def inspect_stage(state, *, include_region_runs=False):
    if type(include_region_runs) is not bool: fail('Region-run readback must be boolean.')
    silhouette = mask(state)
    covered = set().union(*(set(v) for v in state['regions'].values()))
    doc = state['document']; w = doc['width']
    bounds = ([min(p % w for p in silhouette), min(p//w for p in silhouette),
               max(p % w for p in silhouette)+1, max(p//w for p in silhouette)+1] if silhouette else None)
    report = dict(phase=state['phase'], revision=doc['revision'], opaque_pixels=len(silhouette),
                  uncovered_pixels=len(silhouette-covered), bounds=bounds,
                  regions={k: len(v) for k, v in state['regions'].items()}, light=state['light'])
    if 'edit' in state: report['edit'] = edit_report(state)
    if state.get('last_effect', {}).get('revision') == doc['revision']:
        report['last_effect'] = copy.deepcopy(state['last_effect'])
    if include_region_runs:
        report.update(region_runs=runs_by_role(state), region_runs_revision=doc['revision'])
    return report


def advance(state):
    result = copy.deepcopy(state); report = inspect_stage(state); phase = state['phase']
    if phase == 'ready': fail('Drawing is already ready.')
    if not report['opaque_pixels']: fail('Draw a nonempty silhouette first.')
    if phase == 'flats' and report['uncovered_pixels']: fail('Assign every silhouette pixel to a named role.')
    result['phase'] = PHASES[PHASES.index(phase)+1]
    if phase == 'silhouette': layer(result, 'silhouette')['visible'] = False
    result['document']['revision'] += 1
    if 'edit' in result: edit_report(result)
    return result
