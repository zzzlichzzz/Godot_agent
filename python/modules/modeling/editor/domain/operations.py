"""One atomic operation dispatcher for manual and AI document edits."""
from copy import deepcopy
from .document import MAX_MATERIALS, MAX_OPS, fail, ident, keys, material, text, texture, validate
from .mutation import Mutation
import python.modules.modeling.editor.domain.placement as placement
import python.modules.modeling.editor.domain.replication as replication
import python.modules.modeling.editor.domain.structure as structure
from .query import read


def material_add(ctx, op):
    keys(op, {'op','material'}, {'op','material'})
    if len(ctx.doc['materials']) >= MAX_MATERIALS:
        fail('Material budget exceeded before allocation (256).')
    row = material(op['material'], ctx.doc['schema_version'])
    if any(m['id']==row['id'] for m in ctx.doc['materials']):
        fail('Material ID already exists.', 'conflict')
    ctx.doc['materials'].append(row)


def material_set(ctx, op):
    keys(op, {'op','id','changes'}, {'op','id','changes'})
    id = ident(op['id'])
    keys(op['changes'], {'name','color','metallic','roughness'})
    row = next((m for m in ctx.doc['materials'] if m['id']==id), None)
    if row is None:
        fail('Material ID not found.', 'not_found')
    ctx.editable([e['id'] for e in ctx.doc['elements'] if e['material']==id])
    row.update(op['changes'])


def material_delete(ctx, op):
    keys(op, {'op','id'}, {'op','id'})
    id = ident(op['id'])
    if any(e['material']==id for e in ctx.doc['elements']):
        fail('Assign a different material to all referencing parts before deleting this material.', 'conflict')
    if not any(m['id']==id for m in ctx.doc['materials']):
        fail('Material ID not found.', 'not_found')
    ctx.doc['materials'] = [m for m in ctx.doc['materials'] if m['id']!=id]


def material_texture(ctx, op):
    keys(op, {'op', 'id', 'texture'}, {'op', 'id', 'texture'})
    row = next((m for m in ctx.doc['materials'] if m['id'] == ident(op['id'])), None)
    if row is None: fail('Material ID not found.', 'not_found')
    ctx.editable([e['id'] for e in ctx.doc['elements'] if e['material'] == row['id']])
    value = texture(op['texture'], 2)
    if value is not None:
        if ctx.doc['schema_version'] < 3:
            if ctx.doc['schema_version'] == 2:
                for item in ctx.doc['materials']:
                    binding = item.get('texture')
                    if binding is not None: binding['uv_mode'] = 'legacy'
            ctx.doc['schema_version'] = 3
        value['uv_mode'] = 'meter_tile'
    if ctx.doc['schema_version'] in (2, 3):
        for item in ctx.doc['materials']: item.setdefault('texture', None)
    if ctx.doc['schema_version'] in (2, 3):
        row['texture'] = value


def rename(ctx, op):
    keys(op, {'op','name'}, {'op','name'})
    ctx.doc['name'] = text(op['name'])


HANDLERS = dict(structure.HANDLERS, **placement.HANDLERS, **replication.HANDLERS,
                material_add=material_add, material_set=material_set, material_delete=material_delete,
                rename=rename, material_texture=material_texture)


def apply_batch(document, operations, request_id):
    if not isinstance(operations, list) or not 1 <= len(operations) <= MAX_OPS:
        fail('An atomic batch requires between 1 and 256 operations.')
    # Strict input validation and all work occur on detached data. Nothing can
    # observe the copy until the full batch and geometry budgets succeed.
    original = validate(document)
    ctx = Mutation(deepcopy(original), request_id)
    for index, op in enumerate(operations):
        ctx.index = index
        if not isinstance(op, dict) or not isinstance(op.get('op'), str) or op['op'] not in HANDLERS:
            fail('Unknown modeling operation; load the version-1 operation schema.')
        HANDLERS[op['op']](ctx, op)
        ctx.doc = validate(ctx.doc)
    ctx.doc['revision'] = original['revision']+1
    ctx.doc = validate(ctx.doc)
    before = {e['id']:e for e in original['elements']}
    after = {e['id']:e for e in ctx.doc['elements']}
    affected = sorted(id for id in before.keys() | after.keys() if before.get(id) != after.get(id))
    return ctx.doc, dict(revision=ctx.doc['revision'], request_id=request_id, affected_ids=affected,
                         id_mappings=dict(ctx.mappings), stats=read(ctx.doc))
