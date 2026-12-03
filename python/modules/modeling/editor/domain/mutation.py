"""Private bounded mutation context; callers only publish a completed copy."""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import python.modules.modeling.editor.domain.affine as a
from .document import MAX_ELEMENTS, MAX_TRIANGLES, fail, ident, triangle_count
from .query import descendants, element, roots, world_matrices


class Mutation:
    def __init__(self, doc, request):
        self.doc, self.request, self.index = doc, ident(request), 0
        self.mappings = defaultdict(list)

    def row(self, id):
        return element(self.doc, id)

    def fresh(self, source, ordinal=0):
        # ASCII IDs cannot contain ':', making the tuple encoding unambiguous.
        seed = ':'.join(map(str, (self.doc['model_id'], self.request, self.index, ident(source), ordinal)))
        id = 'e_'+sha256(seed.encode()).hexdigest()[:40]
        if any(e['id'] == id for e in self.doc['elements']):
            fail('Generated ID collision; use a fresh request ID.', 'conflict')
        return id

    def available_id(self, proposed):
        id = self.fresh('new') if proposed is None else ident(proposed)
        if any(e['id'] == id for e in self.doc['elements']):
            fail('Element ID already exists.', 'conflict')
        return id

    def parent(self, id):
        if id is not None and self.row(id)['type'] != 'group':
            fail('Parent must be a group.')

    def editable(self, ids, subtree=False, unlock=False):
        checked = [ident(id) for id in ids]
        wanted = descendants(self.doc, checked) if subtree else set(checked)
        for id in wanted:
            row = self.row(id)
            first = True
            while row is not None:
                if row['locked'] and not (unlock and first and len(wanted) == 1):
                    fail('Element or ancestor is locked; unlock it explicitly first.', 'denied')
                first = False
                row = self.row(row['parent']) if row['parent'] else None

    def capacity(self, elements=0, triangles=0):
        if len(self.doc['elements'])+elements > MAX_ELEMENTS:
            fail('Model element budget exceeded before allocation (1000).')
        if sum(triangle_count(e) for e in self.doc['elements'])+triangles > MAX_TRIANGLES:
            fail('Model triangle budget exceeded before allocation (100000).')

    def world_assign(self, id, world, worlds=None):
        row = self.row(id)
        parent = row['parent']
        worlds = worlds or world_matrices(self.doc)
        local = a.compose(a.invert(worlds[parent]), world) if parent else world
        a.assign(row, local)

    def clone(self, ids, ordinal=0):
        selected = roots(self.doc, ids)
        wanted = descendants(self.doc, selected)
        rows = [e for e in self.doc['elements'] if e['id'] in wanted]
        self.capacity(len(rows), sum(triangle_count(e) for e in rows))
        mapping = {e['id']:self.fresh(e['id'], ordinal) for e in rows}
        clones = deepcopy(rows)
        for row in clones:
            old = row['id']
            row['id'] = mapping[old]
            row['parent'] = mapping.get(row['parent'], row['parent'])
            if old in selected:
                row['order'] = max((e['order'] for e in self.doc['elements'] if e['parent']==row['parent']), default=-1)+1
            self.mappings[old].append(row['id'])
        self.doc['elements'].extend(clones)
        return [mapping[id] for id in selected]
