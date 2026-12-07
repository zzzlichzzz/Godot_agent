"""Hierarchy operations preserve complete affine world transforms, including shear."""
import python.modules.modeling.editor.domain.affine as a
from .document import fail, keys, geometry, ident, vec
from .query import descendants, roots, world_matrices
from .topology_ops import HANDLERS as TOPOLOGY_HANDLERS


def add(ctx, op):
    allowed = {'op','id','type','name','parent','position','basis','pivot','geometry','material','visible','locked'}
    keys(op, allowed, {'op','type'})
    kind = op['type']
    defaults = {'box':{'size':[1,1,1]}, 'cylinder':{'radius':.5,'height':1,'segments':24}, 'group':{}, 'mesh':None}
    if not isinstance(kind, str) or kind not in defaults:
        fail('Supported editable elements are box, cylinder, group, and schema-5 mesh.')
    if kind == 'mesh' and (ctx.doc['schema_version'] < 5 or 'geometry' not in op):
        fail('Editable mesh creation requires an explicit schema-5-or-later upgrade and source geometry.')
    if kind == 'mesh' and op.get('material') is not None:
        fail('Editable meshes assign materials to source faces, not to the whole element.')
    geom = geometry(kind, op.get('geometry', defaults[kind]), ctx.doc['schema_version'],
                    {row['id'] for row in ctx.doc['materials']})
    triangles = (sum(len(face['corners'])-2 for face in geom['faces']) if kind == 'mesh'
                 else 12 if kind == 'box' else 4*geom.get('segments', 0))
    ctx.capacity(1, triangles)
    parent = op.get('parent')
    ctx.parent(parent)
    if parent:
        ctx.editable([parent])
    id = ctx.available_id(op.get('id'))
    order = max((e['order'] for e in ctx.doc['elements'] if e['parent']==parent), default=-1)+1
    ctx.doc['elements'].append(dict(id=id, type=kind, name=op.get('name', kind.title()), parent=parent,
        order=order, position=op.get('position', [0,0,0]), basis=op.get('basis', a.I[:]),
        pivot=op.get('pivot', [0,0,0]), geometry=geom, visible=op.get('visible', True),
        locked=op.get('locked', False), material=op.get('material', None if kind in ('group','mesh') else 'default')))


def set_fields(ctx, op):
    keys(op, {'op','id','changes'}, {'op','id','changes'})
    changes = op['changes']
    keys(changes, {'name','position','basis','geometry','material','visible','locked'})
    # Pivot is a dedicated preserve-world operation; hierarchy uses reparent.
    ctx.editable([op['id']], subtree=bool({'position','basis'} & changes.keys()),
                 unlock=changes == {'locked':False})
    ctx.row(op['id']).update(changes)


def mesh_vertex_set(ctx, op):
    keys(op, {'op','id','vertex_id','position'}, {'op','id','vertex_id','position'})
    ctx.editable([op['id']])
    row = ctx.row(op['id'])
    if row['type'] != 'mesh': fail('Vertex editing requires an editable mesh element.')
    vertex = next((item for item in row['geometry']['vertices'] if item['id'] == op['vertex_id']), None)
    if vertex is None: fail('Editable mesh vertex ID not found.', 'not_found')
    vertex['position'] = op['position']


def mesh_corner_uv_set(ctx, op):
    keys(op, {'op','id','corner_id','uv'}, {'op','id','corner_id','uv'})
    ctx.editable([op['id']])
    row = ctx.row(op['id'])
    if row['type'] != 'mesh': fail('UV corner editing requires an editable mesh element.')
    corner = next((corner for face in row['geometry']['faces'] for corner in face['corners']
                   if corner['id'] == op['corner_id']), None)
    if corner is None: fail('Editable mesh corner ID not found.', 'not_found')
    corner['uv'] = op['uv']


def pivot(ctx, op):
    keys(op, {'op','id','value'}, {'op','id','value'})
    ctx.editable([op['id']], subtree=True)
    row = ctx.row(op['id'])
    effective = a.local(row)
    row['pivot'] = vec(op['value'])
    a.assign(row, effective)


def reparent(ctx, op):
    keys(op, {'op','ids','parent'}, {'op','ids','parent'})
    selected = roots(ctx.doc, op['ids'])
    ctx.editable(selected, subtree=True)
    parent = op['parent']
    ctx.parent(parent)
    if parent is not None:
        ctx.editable([parent])
        if parent in descendants(ctx.doc, selected):
            fail('Cannot reparent a group into its own subtree.')
    worlds = world_matrices(ctx.doc)
    order = max((e['order'] for e in ctx.doc['elements'] if e['parent']==parent), default=-1)+1
    for i, id in enumerate(selected):
        ctx.row(id).update(parent=parent, order=order+i)
        ctx.world_assign(id, worlds[id], worlds)


def group(ctx, op):
    keys(op, {'op','ids','id','parent','name'}, {'op','ids'})
    selected = roots(ctx.doc, op['ids'])
    ctx.editable(selected, subtree=True)
    parents = {ctx.row(id)['parent'] for id in selected}
    parent = op.get('parent', next(iter(parents)) if len(parents)==1 else None)
    ctx.parent(parent)
    if parent in descendants(ctx.doc, selected):
        fail('Group parent cannot be inside the selection.')
    id = ctx.available_id(op.get('id'))
    add(ctx, dict(op='add', id=id, type='group', parent=parent, name=op.get('name','Group')))
    reparent(ctx, dict(op='reparent', ids=selected, parent=id))


def ungroup(ctx, op):
    keys(op, {'op','ids'}, {'op','ids'})
    selected = roots(ctx.doc, op['ids'])
    ctx.editable(selected, subtree=True)
    for id in selected:
        group = ctx.row(id)
        if group['type'] != 'group':
            fail('Ungroup requires group IDs.')
        children = [e['id'] for e in ctx.doc['elements'] if e['parent']==id]
        if children:
            reparent(ctx, dict(op='reparent', ids=children, parent=group['parent']))
        ctx.doc['elements'] = [e for e in ctx.doc['elements'] if e['id']!=id]


def delete(ctx, op):
    keys(op, {'op','ids'}, {'op','ids'})
    selected = roots(ctx.doc, op['ids'])
    ctx.editable(selected, subtree=True)
    removed = descendants(ctx.doc, selected)
    ctx.doc['elements'] = [e for e in ctx.doc['elements'] if e['id'] not in removed]


HANDLERS = dict(TOPOLOGY_HANDLERS, **{'add':add, 'set':set_fields, 'mesh_vertex_set':mesh_vertex_set,
            'mesh_corner_uv_set':mesh_corner_uv_set, 'pivot':pivot, 'reparent':reparent,
            'group':group, 'ungroup':ungroup, 'delete':delete})
