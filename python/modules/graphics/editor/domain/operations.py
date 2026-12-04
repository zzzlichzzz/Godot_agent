"""Single atomic, detached command implementation shared by all graphics clients."""
import copy
from .pixels import FIELDS as PIXEL_FIELDS, resize, edit, stroke
from .document import color, decode_pixels, fail, identifier, integer, layer, text, validate
from .generators import validate_generator

FIELDS = dict(PIXEL_FIELDS, **{
    'layer_add': {'id', 'name'}, 'layer_duplicate': {'layer', 'id', 'name'},
    'layer_delete': {'layer'}, 'layer_move': {'layer', 'index'},
    'layer_set': {'layer', 'changes'}, 'rasterize': {'layer'},
    'shader_add': {'id', 'name', 'generator', 'pixels'},
    'shader_set': {'layer', 'generator', 'pixels'},
    'resize': {'width', 'height', 'anchor'}, 'crop': {'rect'},
    'palette_set': {'colors'}, 'document_set': {'name'},
})


def selected(doc, layer_id):
    identifier(layer_id)
    for item in doc['layers']:
        if item['id'] == layer_id: return item
    fail('Unknown graphics layer')


def _add(doc, op):
    identifier(op['id']); text(op['name'])
    if len(doc['layers']) >= 16 or any(v['id'] == op['id'] for v in doc['layers']):
        fail('Duplicate layer identity or sixteen-layer limit')
    if op['op'] == 'layer_duplicate':
        item = copy.deepcopy(selected(doc, op['layer']))
        item.update(id=op['id'], name=op['name'])
    else:
        item = layer(op['id'], op['name'], doc['width'], doc['height'])
        if op['op'] == 'shader_add': _shader(item, op, doc)
    doc['layers'].append(item)


def _shader(item, op, doc):
    generator = validate_generator(op['generator'])
    decode_pixels(op['pixels'], doc['width'], doc['height'])
    item.update(kind='shader', generator=generator, pixels=op['pixels'])


def _one(doc, op):
    kind = op['op']
    if kind in ('layer_add', 'layer_duplicate', 'shader_add'):
        _add(doc, op)
    elif kind in ('resize', 'crop'):
        resize(doc, op)
    elif kind == 'palette_set':
        if not isinstance(op['colors'], list) or not 1 <= len(op['colors']) <= 256: fail('Invalid palette')
        doc['palette'] = [color(v)[:] for v in op['colors']]
    elif kind == 'document_set':
        doc['name'] = text(op['name'])
    else:
        item = selected(doc, op['layer'])
        if kind in PIXEL_FIELDS:
            edit(item, op, doc['width'], doc['height'])
        elif kind == 'layer_delete':
            if len(doc['layers']) == 1: fail('The last layer cannot be removed')
            doc['layers'].remove(item)
        elif kind == 'layer_move':
            index = integer(op['index'], 0, len(doc['layers'])-1, 'Layer index')
            doc['layers'].remove(item); doc['layers'].insert(index, item)
        elif kind == 'layer_set':
            changes = op['changes']
            if not isinstance(changes, dict) or not changes or set(changes)-{'name', 'visible', 'opacity'}:
                fail('Unknown layer property')
            if 'name' in changes: text(changes['name'])
            if 'visible' in changes and type(changes['visible']) is not bool: fail('Expected boolean visibility')
            if 'opacity' in changes: integer(changes['opacity'], 0, 255, 'Opacity')
            item.update(changes)
        elif kind == 'rasterize':
            item.update(kind='raster', generator=None)
        elif kind == 'shader_set':
            if item['kind'] != 'shader': fail('Select a shader layer to regenerate')
            _shader(item, op, doc)


def apply_batch(document, operations):
    doc = validate(document)
    if not isinstance(operations, list) or not 1 <= len(operations) <= 256: fail('Expected 1..256 operations')
    work = 0
    for op in operations:
        if not isinstance(op, dict) or not isinstance(op.get('op'), str) or op['op'] not in FIELDS:
            fail('Unknown graphics operation')
        if set(op) != FIELDS[op['op']] | {'op'}: fail('Unknown or missing operation fields')
        work += (stroke(op, doc['width'], doc['height'])[2]
                 if op['op'] == 'paint' else doc['width']*doc['height'])
        if work > 8*1024*1024: fail('Graphics batch exceeds pixel work budget')
        _one(doc, op)
    return validate(doc)
