"""Authorized editor operation that applies pure shared mesh extrusion."""
from python.modules.modeling.shared.extrude import ExtrusionError, apply, prepare
from .document import fail, keys, number


def extrude(ctx, op):
    keys(op, {'op','id','face_id','distance'}, {'op','id','face_id','distance'})
    distance = number(op['distance'], 1e-9, 1e6)
    ctx.editable([op['id']])
    row = ctx.row(op['id'])
    if row['type'] != 'mesh':
        fail('Face extrusion requires an editable indexed mesh element.')
    try:
        plan = prepare(row['geometry'], op['face_id'], distance)
    except ExtrusionError as error:
        fail(str(error), 'not_found' if str(error).endswith('not found.') else 'invalid_input')
    ctx.capacity(triangles=plan['triangle_delta'])
    used = {item['id'] for item in row['geometry']['vertices']}
    used.update(item['id'] for item in row['geometry']['faces'])
    used.update(item['id'] for item in row['geometry']['uv_islands'])
    used.update(corner['id'] for face in row['geometry']['faces'] for corner in face['corners'])
    ordinal = 0

    def fresh():
        nonlocal ordinal
        value = ctx.fresh('mesh-component', ordinal)
        ordinal += 1
        if value in used:
            fail('Generated component ID collision; use a fresh request ID.', 'conflict')
        used.add(value)
        return value

    apply(row['geometry'], plan, fresh)


HANDLERS = {'mesh_extrude': extrude}
