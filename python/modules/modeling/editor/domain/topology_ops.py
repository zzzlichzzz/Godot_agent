"""Authorized adapters for pure shared topology operators."""
from itertools import count

from python.modules.modeling.shared.extrude import ExtrusionError, apply as extrude_apply, prepare as extrude_plan
from python.modules.modeling.shared.inset import InsetError, apply as inset_apply, prepare as inset_plan
from .document import fail, keys, number


def _mesh_operation(label, error_type, prepare, apply):
    def handle(ctx, op):
        keys(op, {'op','id','face_id','distance'}, {'op','id','face_id','distance'})
        distance = number(op['distance'], 1e-9, 1e6)
        ctx.editable([op['id']])
        row = ctx.row(op['id'])
        if row['type'] != 'mesh':
            fail(f'{label} requires an editable indexed mesh element.')
        try:
            plan = prepare(row['geometry'], op['face_id'], distance)
        except error_type as error:
            fail(str(error), 'not_found' if str(error).endswith('not found.') else 'invalid_input')
        ctx.capacity(triangles=plan['triangle_delta'])
        used = ({item['id'] for key in ('vertices','faces','uv_islands')
                 for item in row['geometry'][key]} |
                {corner['id'] for face in row['geometry']['faces'] for corner in face['corners']})
        next_id = count()

        def fresh():
            value = ctx.fresh('mesh-component', next(next_id))
            if value in used:
                fail('Generated component ID collision; use a fresh request ID.', 'conflict')
            used.add(value)
            return value

        apply(row['geometry'], plan, fresh)
    return handle

HANDLERS = {
    'mesh_extrude': _mesh_operation('Face extrusion', ExtrusionError, extrude_plan, extrude_apply),
    'mesh_inset': _mesh_operation('Face inset', InsetError, inset_plan, inset_apply),
}
