"""Editor-owned authorization for rigid clip edits."""
from .document import fail, ident, keys
from python.modules.modeling.shared.animations import target_ids


def clip_targets(clip):
    return target_ids(clip)


def clip_set(ctx, op):
    keys(op, {'op', 'clip'}, {'op', 'clip'})
    if ctx.doc['schema_version'] != 6:
        fail('Rigid clips require an explicit schema-6 upgrade.')
    clip = op['clip']
    if not isinstance(clip, dict): fail('Rigid clip must be a bounded object.')
    clip_id = ident(clip.get('id'))
    current = next((row for row in ctx.doc['animations'] if row['id'] == clip_id), None)
    ctx.editable(clip_targets(clip) + (clip_targets(current) if current else []))
    if current is None:
        ctx.doc['animations'].append(clip)
    else:
        current.clear()
        current.update(clip)


def clip_remove(ctx, op):
    keys(op, {'op', 'id'}, {'op', 'id'})
    if ctx.doc['schema_version'] != 6:
        fail('Rigid clips require an explicit schema-6 upgrade.')
    clip_id = ident(op['id'])
    current = next((row for row in ctx.doc['animations'] if row['id'] == clip_id), None)
    if current is None: fail('Rigid animation clip ID not found.', 'not_found')
    ctx.editable(clip_targets(current))
    ctx.doc['animations'].remove(current)


HANDLERS = {'animation_clip_set': clip_set, 'animation_clip_remove': clip_remove}
