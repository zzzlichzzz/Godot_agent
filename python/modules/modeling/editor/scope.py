"""Explicit provider context and selection preservation, independent of transport."""
from copy import deepcopy
from .domain.document import ELEMENT_KEYS, fail, ident, validate
from .domain.query import descendants, read
from .serialization import digest


def context(document, ids, fields):
    doc = validate(document)
    if not isinstance(ids, list) or len(ids)>100:
        fail('Select at most 100 context IDs.')
    ids = [ident(value) for value in ids]
    allowed = ELEMENT_KEYS | {'animations'}
    if (not isinstance(fields, list) or not 1<=len(fields)<=len(allowed)
            or any(not isinstance(f,str) or f not in allowed for f in fields) or len(set(fields))!=len(fields)):
        fail('Select explicit supported context fields.')
    if 'animations' in fields and not {'id','type'} <= set(fields):
        fail('Animation context requires stable element IDs and element types.')
    read(doc, 'elements', ids=ids, fields=['id'])
    selected = sorted(descendants(doc, ids))
    if len(selected)>100:
        fail('Selected subtree exceeds 100 context IDs; select a smaller scope.')
    selected_rows = [e for e in doc['elements'] if e['id'] in selected]
    requested_geometry, requested_animations = 'geometry' in fields, 'animations' in fields
    projected_fields = sorted(set(fields)-{'geometry', 'animations'})
    rows = read(doc, 'elements', ids=selected, fields=projected_fields)['items']
    if requested_geometry:
        # Primitive geometry remains directly readable. Editable topology is
        # separately available only through addressed, bounded component pages.
        for row, source in zip(rows, selected_rows):
            if source['type'] != 'mesh':
                row['geometry'] = deepcopy(source['geometry'])
    material_ids = sorted({material for e in selected_rows
                            for material in ([e['material']] if e['type'] != 'mesh' else
                                             [face['material'] for face in e['geometry']['faces']]) if material})
    materials = read(doc, 'materials', ids=material_ids)['items'] if 'material' in fields else []
    result = dict(revision=doc['revision'], source_digest=digest(doc), ids=selected,
                  fields=sorted(fields), summary=read(doc), elements=rows, materials=materials,
                  additions=True, images=False)
    if requested_animations:
        result['animations'] = (read(doc, 'animations', ids=selected)['items']
                                if doc['schema_version'] == 6 and selected else [])
    return result


def check_scope(base, candidate, ids, fields=None):
    base, candidate = validate(base), validate(candidate)
    selected = {ident(value) for value in ids}
    old = {e['id']:e for e in base['elements']}
    new = {e['id']:e for e in candidate['elements']}
    if not selected <= old.keys():
        fail('Unknown scope ID.', 'denied')
    migrated_texture_schema = (base['schema_version'] < candidate['schema_version']
                               and candidate['schema_version'] in (3, 4, 5, 6))
    for key in ('model_id','units'):
        if base[key]!=candidate[key]:
            fail('Proposal changed immutable scope metadata.', 'denied')
    if base['schema_version'] != candidate['schema_version'] and not migrated_texture_schema:
        fail('Proposal changed immutable scope metadata.', 'denied')
    if selected!=old.keys() and base['name']!=candidate['name']:
        fail('Model name lies outside the selected scope.', 'denied')
    for id, row in old.items():
        if id not in selected and new.get(id)!=row:
            fail('Proposal changed an element outside the approved scope.', 'denied')
    added = new.keys()-old.keys()
    for id in added:
        parent = new[id]['parent']
        if parent is not None and parent not in selected and parent not in added:
            fail('New element parent lies outside the approved scope.', 'denied')
    old_clips = {clip['id']:clip for clip in base.get('animations', [])}
    new_clips = {clip['id']:clip for clip in candidate.get('animations', [])}
    changed_clips = {id for id in old_clips.keys() | new_clips.keys()
                     if old_clips.get(id) != new_clips.get(id)}
    if changed_clips:
        if 'animations' not in set(fields or []):
            fail('Animation clips lie outside the approved field scope.', 'denied')
        allowed_targets = selected | set(added)
        for id in changed_clips:
            targets = {track['element_id'] for clip in (old_clips.get(id), new_clips.get(id)) if clip
                       for track in clip['tracks']}
            if not targets <= allowed_targets:
                fail('Animation targets lie outside the approved element scope.', 'denied')
    protected = {e['material'] for e in old.values() if e['id'] not in selected and e['material']}
    protected.update(face['material'] for e in old.values() if e['id'] not in selected and e['type'] == 'mesh'
                     for face in e['geometry']['faces'])
    previous_materials = {m['id']:m for m in base['materials']}
    current_materials = {m['id']:m for m in candidate['materials']}
    for id in protected:
        current = current_materials.get(id)
        if migrated_texture_schema and current is not None:
            current = deepcopy(current)
            binding = current.get('texture')
            if (binding is not None and base['schema_version'] < 4
                    and candidate['schema_version'] in (4, 5)):
                if binding.pop('uv_faces') != {}:
                    fail('Shared material lies outside the approved scope.', 'denied')
            if base['schema_version'] == 1:
                if binding is not None:
                    fail('Shared material lies outside the approved scope.', 'denied')
                current.pop('texture', None)
            elif base['schema_version'] == 2:
                if binding is not None:
                    if binding.get('uv_mode') != 'legacy':
                        fail('Shared material lies outside the approved scope.', 'denied')
                    binding.pop('uv_mode')
        if current != previous_materials[id]:
            fail('Shared material lies outside the approved scope.', 'denied')
    return deepcopy(candidate)


def diagnostic_feedback(report, ids, fields, document=None):
    """Project derived feedback through the same ID/field consent as source rows."""
    selected, approved = set(ids), set(fields)
    geometry = {'geometry','position','basis','parent','pivot'} <= approved
    parents = {e['id']:e['parent'] for e in (document or {}).get('elements', [])}

    def visible_transform(id):
        if id not in parents:
            return False
        while id is not None:
            if id not in selected:
                return False
            id = parents[id]
        return True

    issues = []
    for row in report['issues']:
        if row.get('code') == 'surface_analysis_incomplete':
            issues.append(deepcopy(row))  # bounded status, no part data
            continue
        if row.get('element_id') not in selected or (
                'other_element_id' in row and row['other_element_id'] not in selected):
            continue
        keys = {'code','severity','element_id','other_element_id','repair_applied','hint'}
        if 'name' in approved:
            keys |= {'name','other_name'}
        if {'type','geometry'} <= approved:
            keys |= {'face','other_face','face_space'}
        if geometry and all(visible_transform(row[key]) for key in
                            ('element_id','other_element_id') if key in row):
            keys |= {'triangle','other_triangle','point','normal','overlap_area','coordinate_space'}
        projected = {key:deepcopy(value) for key,value in row.items() if key in keys}
        if len(projected) != len(row):
            projected['details_omitted'] = True
        issues.append(projected)
    return dict(deepcopy(report), issues=issues, omitted_issues=len(report['issues'])-len(issues))
