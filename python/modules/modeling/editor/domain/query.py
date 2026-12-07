"""Addressed, paginated data queries. No implicit document or mesh transmission."""
import copy
import python.modules.modeling.editor.domain.affine as a
from .document import ELEMENT_KEYS, fail, ident, integer, validate, triangle_count
from .mesh import vertices


def world_matrices(doc):
    by_id, result = {e['id']:e for e in doc['elements']}, {}
    def visit(e):
        if e['id'] not in result:
            p = by_id.get(e['parent'])
            result[e['id']] = a.compose(visit(p), a.local(e)) if p else a.local(e)
        return result[e['id']]
    for e in doc['elements']:
        visit(e)
    return result


def element(doc, id):
    ident(id)
    row = next((e for e in doc['elements'] if e['id'] == id), None)
    if row is None:
        fail('Element ID not found.', 'not_found')
    return row


def descendants(doc, ids):
    for id in ids:
        element(doc, id)
    wanted = set(ids)
    # Depth is bounded at input; no recursion or unbounded fixed-point loop.
    for _ in range(64):
        more = {e['id'] for e in doc['elements'] if e['parent'] in wanted}
        if more <= wanted:
            break
        wanted |= more
    return wanted


def roots(doc, ids):
    if not isinstance(ids, list) or not ids or len(ids) > 1000:
        fail('Select between 1 and 1000 element IDs.')
    selected = {ident(id) for id in ids}
    if len(selected) != len(ids):
        fail('Duplicate selected ID.')
    rows = {e['id']:e for e in doc['elements']}
    for id in selected:
        element(doc, id)
    result = []
    for id in sorted(selected):
        parent = rows[id]['parent']
        while parent is not None and parent not in selected:
            parent = rows[parent]['parent']
        if parent is None:
            result.append(id)
    return result


def frame(doc, space, worlds=None):
    # Explicit group selectors avoid colliding with a valid group ID "world".
    explicit = isinstance(space, dict)
    if explicit:
        if set(space) != {'group'}:
            fail('Explicit coordinate frame requires exactly one group ID.')
        space = space['group']
    if not isinstance(space, str):
        fail('Coordinate frame must be world or an explicit group ID.')
    if space == 'world' and not explicit:
        return a.I[:], a.ZERO[:]
    group = element(doc, space)
    if group['type'] != 'group':
        fail('Coordinate space must be world or a group ID.')
    return (worlds or world_matrices(doc))[space]


def bounds(doc, ids=None, space='world'):
    worlds = world_matrices(doc)
    inv = a.invert(frame(doc, space, worlds))
    selected = descendants(doc, ids) if ids is not None else {e['id'] for e in doc['elements']}
    low, high = [float('inf')]*3, [float('-inf')]*3
    found = False
    for e in doc['elements']:
        if e['id'] not in selected:
            continue
        transform = a.compose(inv, worlds[e['id']])
        for p in vertices(e):
            found = True
            p = a.point(transform, p)
            low = [min(low[i], p[i]) for i in range(3)]
            high = [max(high[i], p[i]) for i in range(3)]
    if not found:
        return None
    return dict(min=low, max=high, size=a.sub(high, low), center=a.mul(a.add(low, high), .5))


def placements(doc, ids):
    doc = validate(doc)
    selected = read(doc, 'elements', ids=ids, fields=['id'], limit=100)
    if selected['next_offset'] is not None:
        fail('Read at most 100 placements per page.')
    worlds = world_matrices(doc)
    rows = {e['id']:e for e in doc['elements']}
    result = []
    for selected_row in selected['items']:
        id = selected_row['id']
        effective = worlds[id]
        result.append(dict(id=id, basis=effective[0], origin=effective[1],
                           pivot_world=a.point(effective, rows[id]['pivot']),
                           bounds=bounds(doc, [id]), descendant_ids=sorted(descendants(doc,[id]))))
    return dict(revision=doc['revision'], items=result)


def read(doc, view='summary', ids=None, subtree=None, fields=None, offset=0, limit=100, component=None):
    doc = validate(doc)
    integer(offset, 0, 1000000)
    integer(limit, 1, 100)
    if view == 'summary':
        return dict(model_id=doc['model_id'], revision=doc['revision'], name=doc['name'],
            elements=len(doc['elements']), parts=sum(e['type'] != 'group' for e in doc['elements']),
            triangles=sum(triangle_count(e) for e in doc['elements']), materials=len(doc['materials']),
            bounds=bounds(doc))
    if view == 'topology':
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 100
                or component not in ('vertices', 'faces', 'corners') or subtree is not None or fields is not None):
            fail('Topology reads require explicit mesh IDs and one bounded component view.')
        selected = {ident(id) for id in ids}
        rows = [row for row in doc['elements'] if row['id'] in selected]
        if len(rows) != len(selected):
            fail('Selected topology element not found.', 'not_found')
        if any(row['type'] != 'mesh' for row in rows):
            fail('Topology reads are supported only for editable mesh elements.')
        items = []
        for row in rows:
            geometry = row['geometry']
            if component == 'vertices':
                items.extend(dict(element_id=row['id'], id=vertex['id'], position=copy.deepcopy(vertex['position']))
                             for vertex in geometry['vertices'])
            elif component == 'faces':
                items.extend(dict(element_id=row['id'], id=face['id'], material=face['material'],
                                  uv_island=face['uv_island'], corner_ids=[corner['id'] for corner in face['corners']])
                             for face in geometry['faces'])
            else:
                items.extend(dict(element_id=row['id'], face_id=face['id'], id=corner['id'],
                                  vertex_id=corner['vertex'], uv=copy.deepcopy(corner['uv']))
                             for face in geometry['faces'] for corner in face['corners'])
        page = items[offset:offset+limit]
        return dict(revision=doc['revision'], component=component, items=page, total=len(items),
                    next_offset=offset+limit if offset+limit < len(items) else None)
    if view == 'animations':
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 100 or subtree is not None
                or fields is not None or component is not None or doc['schema_version'] != 6):
            fail('Animation reads require schema 6, explicit element IDs and a bounded page.')
        selected = {ident(id) for id in ids}
        if not selected <= {row['id'] for row in doc['elements']}:
            fail('Selected animation target not found.', 'not_found')
        rows = [clip for clip in doc['animations']
                if {track['element_id'] for track in clip['tracks']} <= selected]
        page = copy.deepcopy(rows[offset:offset+limit])
        return dict(revision=doc['revision'], items=page, total=len(rows),
                    next_offset=offset+limit if offset+limit < len(rows) else None)
    if view not in ('elements', 'tree', 'materials'):
        fail('Unknown read view.')
    allowed = {'id','name','color','metallic','roughness','texture'} if view == 'materials' else ELEMENT_KEYS
    defaults = ['id','name','type','parent','order','visible','locked']
    material_defaults = allowed - ({'texture'} if doc['schema_version']==1 else set())
    fields = fields if fields is not None else (sorted(material_defaults) if view=='materials' else defaults)
    if not isinstance(fields, list) or any(not isinstance(f, str) or f not in allowed for f in fields):
        fail('Unsupported requested field.')
    rows = doc['materials'] if view == 'materials' else doc['elements']
    if ids is not None:
        if not isinstance(ids, list) or len(ids) > 1000:
            fail('Invalid ID selection.')
        selected = {ident(id) for id in ids}
        if not selected <= {r['id'] for r in rows}:
            fail('Selected ID not found.', 'not_found')
        rows = [r for r in rows if r['id'] in selected]
    if subtree is not None:
        if view == 'materials':
            fail('Materials do not have subtrees.')
        selected = descendants(doc, [subtree])
        rows = [r for r in rows if r['id'] in selected]
    if view != 'materials' and 'geometry' in fields and any(row['type'] == 'mesh' for row in rows):
        fail('Read editable mesh geometry through the paged topology view.')
    page = [{f:copy.deepcopy(r.get(f)) for f in fields} for r in rows[offset:offset+limit]]
    return dict(revision=doc['revision'], items=page, total=len(rows),
                next_offset=offset+limit if offset+limit < len(rows) else None)
