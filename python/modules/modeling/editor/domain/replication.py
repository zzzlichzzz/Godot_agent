"""Deterministic subtree copies, regular repeats and handedness-safe reflection."""
import python.modules.modeling.editor.domain.affine as a
from .document import boolean, fail, integer, keys, number, triangle_count, vec
from .query import descendants, frame, roots, world_matrices


def duplicate(ctx, op):
    keys(op, {'op','ids','offset','space'}, {'op','ids','space'})
    selected = roots(ctx.doc, op['ids'])
    ctx.editable(selected, subtree=True)
    worlds = world_matrices(ctx.doc)
    offset = a.vector(frame(ctx.doc, op['space'], worlds)[0], vec(op.get('offset',[0,0,0])))
    clones = ctx.clone(selected)
    for old, new in zip(selected, clones):
        ctx.world_assign(new, (worlds[old][0], a.add(worlds[old][1], offset)))


def repeat(ctx, op):
    keys(op, {'op','ids','count','step','space'}, {'op','ids','count','step','space'})
    selected = roots(ctx.doc, op['ids'])
    ctx.editable(selected, subtree=True)
    count = integer(op['count'], 1, 999)  # count is additional copies, not total instances
    wanted = descendants(ctx.doc, selected)
    rows = [e for e in ctx.doc['elements'] if e['id'] in wanted]
    ctx.capacity(len(rows)*count, sum(triangle_count(e) for e in rows)*count)
    worlds = world_matrices(ctx.doc)
    step = a.vector(frame(ctx.doc, op['space'], worlds)[0], vec(op['step']))
    for i in range(1, count+1):
        clones = ctx.clone(selected, i)
        for old, new in zip(selected, clones):
            ctx.world_assign(new, (worlds[old][0], a.add(worlds[old][1], a.mul(step,i))))


def mirror(ctx, op):
    fields = {'op','ids','axis','plane','space','copy'}
    keys(op, fields, fields)
    selected = roots(ctx.doc, op['ids'])
    ctx.editable(selected, subtree=True)
    wanted = descendants(ctx.doc, selected)
    if any(row['id'] in wanted and row['type'] == 'mesh' for row in ctx.doc['elements']):
        fail('Mirroring editable meshes is unavailable until authored topology can be reflected safely.', 'unavailable')
    if op['axis'] not in ('x','y','z'):
        fail('Mirror axis must be x, y or z.')
    axis, plane = ('x','y','z').index(op['axis']), number(op['plane'])
    worlds = world_matrices(ctx.doc)
    coordinate_frame = frame(ctx.doc, op['space'], worlds)
    if op['space'] in descendants(ctx.doc, selected):
        fail('Mirror frame cannot be part of the mirrored selection.')
    reflect = a.reflection(axis)
    offset = [0,0,0]
    offset[axis] = 2*plane
    # World reflection in an explicit affine group coordinate frame.
    reflection = a.compose(coordinate_frame, a.compose((reflect, offset), a.invert(coordinate_frame)))
    if boolean(op['copy']):
        clones = ctx.clone(selected)
    else:
        clones = selected
    # Local Z reflection is a symmetry for EVERY supported regular cylinder,
    # including odd segment counts. Local X is not (ADR-0113 correction).
    compensation = a.reflection(2)
    targets = {new:old for old,new in zip(selected, clones)}
    wanted = descendants(ctx.doc, clones)
    for row in ctx.doc['elements']:
        if row['id'] not in wanted:
            continue
        row['pivot'] = a.vector(compensation, row['pivot'])
        if row['id'] not in targets:
            row['position'] = a.vector(compensation, row['position'])
            row['basis'] = a.matrix(compensation, a.matrix(row['basis'], compensation))
    for new, old in targets.items():
        reflected = a.compose(reflection, worlds[old])
        ctx.world_assign(new, (a.matrix(reflected[0], compensation), reflected[1]), worlds)


HANDLERS = {'duplicate':duplicate, 'repeat':repeat, 'mirror':mirror}
