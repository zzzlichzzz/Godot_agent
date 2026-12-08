"""Atomic multi-frame batches, with bounded total nested work."""
import copy
from python.modules.graphics.shared.document import identifier, integer, text, color, new_document as raster, fail
from .document import validate, selected
from .drawing import edit

FIELDS = {'frame_add': {'id', 'name', 'duration_ms'}, 'frame_duplicate': {'frame', 'id', 'name'},
    'frame_delete': {'frame'}, 'frame_move': {'frame', 'index'}, 'frame_set': {'frame', 'changes'},
    'frame_edit': {'frame', 'operations'}, 'palette_set': {'colors'}, 'animation_set': {'changes'}}


def apply_batch(document, operations):
    doc = validate(document)
    if not isinstance(operations, list) or not 1 <= len(operations) <= 256: fail('Use 1..256 animation operations')
    work = 0
    for op in operations:
        if not isinstance(op, dict) or not isinstance(op.get('op'), str) or op['op'] not in FIELDS:
            fail('Unknown animation operation')
        kind = op['op']
        if set(op) != FIELDS[kind] | {'op'}: fail('Unknown/missing animation operation fields')
        work += 1
        if kind in ('frame_add', 'frame_duplicate'):
            id, name = identifier(op['id']), text(op['name'])
            if len(doc['frames']) == 16 or any(v['id'] == id for v in doc['frames']): fail('Duplicate frame ID or sixteen-frame limit')
            if kind == 'frame_duplicate':
                frame = copy.deepcopy(selected(doc, op['frame'])); frame.update(id=id, name=name); frame['image']['id'] = id
            else:
                frame = dict(id=id, name=name, duration_ms=integer(op['duration_ms'], 20, 2000),
                    image=raster(id, name, doc['width'], doc['height']))
            frame['image']['palette'] = copy.deepcopy(doc['palette']); doc['frames'].append(frame)
        elif kind == 'palette_set':
            colors = op['colors']
            if not isinstance(colors, list) or not 1 <= len(colors) <= 32: fail('Use 1..32 palette colors')
            doc['palette'] = [color(v)[:] for v in colors]
            for frame in doc['frames']: frame['image']['palette'] = copy.deepcopy(colors)
        elif kind == 'animation_set':
            changes = op['changes']
            if not isinstance(changes, dict) or not changes or set(changes)-{'name', 'loop'}: fail('Unknown animation property')
            if 'name' in changes: text(changes['name'])
            if 'loop' in changes and type(changes['loop']) is not bool: fail('Loop must be boolean')
            doc.update(changes)
        else:
            frame = selected(doc, op['frame'])
            if kind == 'frame_delete':
                if len(doc['frames']) == 1: fail('Cannot delete last frame')
                doc['frames'].remove(frame)
            elif kind == 'frame_move':
                index = integer(op['index'], 0, len(doc['frames'])-1)
                doc['frames'].remove(frame); doc['frames'].insert(index, frame)
            elif kind == 'frame_set':
                changes = op['changes']
                if not isinstance(changes, dict) or not changes or set(changes)-{'name', 'duration_ms'}: fail('Unknown frame property')
                if 'name' in changes: text(changes['name'])
                if 'duration_ms' in changes: integer(changes['duration_ms'], 20, 2000)
                frame.update(changes)
            else:
                edits = op['operations']
                if not isinstance(edits, list) or not 1 <= len(edits) <= 256: fail('Use 1..256 frame edits')
                work += len(edits)
                if work > 256: fail('Use at most 256 total nested operations per batch')
                for drawing in edits: frame['image'] = edit(frame['image'], drawing)
        if work > 256: fail('Use at most 256 total nested operations per batch')
    return validate(doc)
