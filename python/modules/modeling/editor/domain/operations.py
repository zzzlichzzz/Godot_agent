"""One atomic operation dispatcher for manual and AI document edits."""
from copy import deepcopy
from .document import MAX_MATERIALS, MAX_OPS, fail, ident, keys, material, text, texture, validate
from .mutation import Mutation
import python.modules.modeling.editor.domain.placement as placement
import python.modules.modeling.editor.domain.replication as replication
import python.modules.modeling.editor.domain.structure as structure
import python.modules.modeling.editor.domain.animation_ops as animation_ops
from .query import read


def material_users(document, material_id):
    return [element['id'] for element in document['elements']
            if element['material'] == material_id or
            element['type'] == 'mesh' and any(face['material'] == material_id
                                              for face in element['geometry']['faces'])]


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
    ctx.editable(material_users(ctx.doc, id))
    row.update(op['changes'])


def material_delete(ctx, op):
    keys(op, {'op','id'}, {'op','id'})
    id = ident(op['id'])
    if material_users(ctx.doc, id):
        fail('Assign a different material to all referencing parts before deleting this material.', 'conflict')
    if not any(m['id']==id for m in ctx.doc['materials']):
        fail('Material ID not found.', 'not_found')
    ctx.doc['materials'] = [m for m in ctx.doc['materials'] if m['id']!=id]


def texture_upgrade(doc, version):
    if doc['schema_version'] < version:
        for item in doc['materials']:
            binding = item.setdefault('texture', None)
            if binding is not None:
                binding.setdefault('uv_mode', 'legacy')
                if version >= 4: binding.setdefault('uv_faces', {})
        doc['schema_version'] = version


def schema_upgrade(ctx, op):
    keys(op, {'op','version'}, {'op','version'})
    target = op['version']
    if type(target) is not int or target not in (5, 6) or ctx.doc['schema_version'] >= target:
        fail('Only explicit upgrades to editable-mesh schema 5 or rigid-animation schema 6 are supported.')
    for row in ctx.doc['materials']:
        binding = row.setdefault('texture', None)
        if binding is not None:
            binding.setdefault('uv_mode', 'legacy')
            binding.setdefault('uv_faces', {})
    if target >= 6: ctx.doc['animations'] = []
    ctx.doc['schema_version'] = target


def material_texture(ctx, op):
    keys(op, {'op', 'id', 'texture'}, {'op', 'id', 'texture'})
    row = next((m for m in ctx.doc['materials'] if m['id'] == ident(op['id'])), None)
    if row is None: fail('Material ID not found.', 'not_found')
    ctx.editable(material_users(ctx.doc, row['id']))
    value = texture(op['texture'], 2)
    if value is not None:
        texture_upgrade(ctx.doc, max(3, ctx.doc['schema_version']))
        value['uv_mode'] = 'meter_tile'
        if ctx.doc['schema_version'] >= 4: value['uv_faces'] = {}
    if ctx.doc['schema_version'] >= 2:
        row['texture'] = value


def material_uv(ctx, op):
    keys(op, {'op', 'id', 'uv_mode', 'faces'}, {'op', 'id', 'uv_mode', 'faces'})
    if op['uv_mode'] != 'meter_tile': fail('Explicit metre-tile UV mode is required.')
    row = next((m for m in ctx.doc['materials'] if m['id'] == ident(op['id'])), None)
    if row is None: fail('Material ID not found.', 'not_found')
    ctx.editable(material_users(ctx.doc, row['id']))
    if row.get('texture') is None: fail('Assign a PNG before editing material UV mapping.')
    binding = texture(dict(row['texture'], uv_mode=op['uv_mode'], uv_faces=op['faces'], repeat=True), 4)
    texture_upgrade(ctx.doc, 4)
    row['texture'] = binding


def rename(ctx, op):
    keys(op, {'op','name'}, {'op','name'})
    ctx.doc['name'] = text(op['name'])


HANDLERS = dict(structure.HANDLERS, **placement.HANDLERS, **replication.HANDLERS,
                **animation_ops.HANDLERS,
                material_add=material_add, material_set=material_set, material_delete=material_delete,
                rename=rename, material_texture=material_texture, material_uv=material_uv,
                upgrade_schema=schema_upgrade)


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
