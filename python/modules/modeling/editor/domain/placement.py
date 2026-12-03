"""Explicit-space transforms and bbox attachment (no Euler decomposition of shear)."""
import python.modules.modeling.editor.domain.affine as a
from .document import fail, keys, number, vec
from .query import bounds, descendants, frame, roots, world_matrices


def transform(ctx, op):
    keys(op, {'op','ids','kind','space','value','center'}, {'op','ids','kind','space','value'})
    selected = roots(ctx.doc, op['ids'])
    ctx.editable(selected, subtree=True)
    kind, space, value = op['kind'], op['space'], vec(op['value'])
    if kind not in ('translate','rotate','scale') or space not in ('local','world'):
        fail('Transform requires translate/rotate/scale and explicit local/world space.')
    if kind=='scale' and min(value) < 1e-5:
        fail('Scale must be positive; use mirror for reflection.')
    if 'center' in op and space!='world':
        fail('An explicit transform center is supported in world space only.')
    worlds = world_matrices(ctx.doc)
    for id in selected:
        row = ctx.row(id)
        if space=='local':
            if kind=='translate':
                row['position'] = a.add(row['position'], a.vector(row['basis'], value))
            else:
                delta = a.euler(value) if kind=='rotate' else a.diagonal(value)
                row['basis'] = a.matrix(row['basis'], delta)
            continue
        world = worlds[id]
        if kind=='translate':
            result = world[0], a.add(world[1], value)
        else:
            center = vec(op['center']) if 'center' in op else a.point(world, row['pivot'])
            delta = a.euler(value) if kind=='rotate' else a.diagonal(value)
            result = a.matrix(delta, world[0]), a.add(center, a.vector(delta, a.sub(world[1], center)))
        ctx.world_assign(id, result, worlds)


def oriented(basis):
    columns = [basis[i:i+3] for i in (0,3,6)]
    unit = [a.normal(c) for c in columns]
    if any(abs(a.dot(unit[i], unit[j])) > 1e-8 for i,j in ((0,1),(1,2),(0,2))):
        fail('Orientation matching cannot decompose shear; use preserve orientation or an explicit basis.')
    return unit, [a.length(c) for c in columns]


def side(box, name, axis):
    if box is None:
        fail('Alignment requires a subtree containing geometry.')
    return box[name][axis]


def align(ctx, op):
    fields = {'op','ids','target','space','axis','source_side','target_side','offset','orientation'}
    keys(op, fields, fields)
    selected = roots(ctx.doc, op['ids'])
    ctx.editable(selected, subtree=True)
    target = ctx.row(op['target'])
    if target['id'] in descendants(ctx.doc, selected):
        fail('Alignment target must be outside the moving selection.')
    if op['axis'] not in ('x','y','z') or op['source_side'] not in ('min','center','max') or op['target_side'] not in ('min','center','max'):
        fail('Alignment requires x/y/z axis and min/center/max bbox sides.')
    if op['orientation'] not in ('preserve','match'):
        fail('Alignment orientation must explicitly be preserve or match.')
    offset = number(op['offset'])
    axis = ('x','y','z').index(op['axis'])
    worlds = world_matrices(ctx.doc)
    coordinate_frame = frame(ctx.doc, op['space'], worlds)
    if op['space'] in descendants(ctx.doc, selected):
        fail('Alignment coordinate frame cannot be moved by this operation.')
    target_side = side(bounds(ctx.doc, [target['id']], op['space']), op['target_side'], axis)
    for id in selected:
        if op['orientation']=='match':
            orientation, _ = oriented(worlds[target['id']][0])
            _, sizes = oriented(worlds[id][0])
            basis = [v*sizes[i] for i,col in enumerate(orientation) for v in col]
            pivot = a.point(worlds[id], ctx.row(id)['pivot'])
            ctx.world_assign(id, (basis, a.sub(pivot, a.vector(basis, ctx.row(id)['pivot']))), worlds)
        source = side(bounds(ctx.doc, [id], op['space']), op['source_side'], axis)
        delta = [0,0,0]
        delta[axis] = target_side+offset-source
        current = world_matrices(ctx.doc)[id]
        ctx.world_assign(id, (current[0], a.add(current[1], a.vector(coordinate_frame[0], delta))))


HANDLERS = {'transform':transform, 'align':align}
