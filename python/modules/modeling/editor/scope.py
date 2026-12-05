"""Explicit provider context and selection preservation, independent of transport."""
from copy import deepcopy
from .domain.document import ELEMENT_KEYS, fail, ident, validate
from .domain.query import descendants, read
from .session import digest


def context(document, ids, fields):
    doc = validate(document)
    if not isinstance(ids, list) or len(ids)>100:
        fail('Select at most 100 context IDs.')
    ids = [ident(value) for value in ids]
    if (not isinstance(fields, list) or not 1<=len(fields)<=len(ELEMENT_KEYS)
            or any(not isinstance(f,str) or f not in ELEMENT_KEYS for f in fields) or len(set(fields))!=len(fields)):
        fail('Select explicit supported context fields.')
    read(doc, 'elements', ids=ids, fields=['id'])
    selected = sorted(descendants(doc, ids))
    if len(selected)>100:
        fail('Selected subtree exceeds 100 context IDs; select a smaller scope.')
    rows = read(doc, 'elements', ids=selected, fields=sorted(fields))['items']
    material_ids = sorted({e['material'] for e in doc['elements'] if e['id'] in selected and e['material']})
    materials = read(doc, 'materials', ids=material_ids)['items'] if 'material' in fields else []
    return dict(revision=doc['revision'], source_digest=digest(doc), ids=selected,
                fields=sorted(fields), summary=read(doc), elements=rows, materials=materials,
                additions=True, images=False)


def check_scope(base, candidate, ids):
    base, candidate = validate(base), validate(candidate)
    selected = {ident(value) for value in ids}
    old = {e['id']:e for e in base['elements']}
    new = {e['id']:e for e in candidate['elements']}
    if not selected <= old.keys():
        fail('Unknown scope ID.', 'denied')
    migrated_texture_schema = base['schema_version'] in (1, 2) and candidate['schema_version'] == 3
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
    protected = {e['material'] for e in old.values() if e['id'] not in selected and e['material']}
    previous_materials = {m['id']:m for m in base['materials']}
    current_materials = {m['id']:m for m in candidate['materials']}
    for id in protected:
        current = current_materials.get(id)
        if migrated_texture_schema and current is not None:
            current = deepcopy(current)
            binding = current.get('texture')
            if base['schema_version'] == 1:
                if binding is not None:
                    fail('Shared material lies outside the approved scope.', 'denied')
                current.pop('texture', None)
            else:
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
