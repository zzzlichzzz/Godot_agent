"""Authorized dispatcher adapters for pure shared topology operators."""
from python.modules.modeling.shared.topology import OPERATORS
from .document import fail, keys, number


def _handler(name, fields, prepare, apply, bounds):
    def handle(ctx, request):
        keys(request, {'op', 'id', *fields}, {'op', 'id', *fields})
        args = [request[field] for field in fields]
        for index, low, high in bounds:
            args[index] = number(args[index], low, high)
            if args[index] != args[index]:
                fail('Topology dimensions must be finite.')
        ctx.editable([request['id']])
        row = ctx.row(request['id'])
        if row['type'] != 'mesh':
            fail(f'{name} requires an editable indexed mesh element.')
        try:
            plan = prepare(row['geometry'], *args)
        except ValueError as error:
            message = str(error)
            fail(message, 'not_found' if message.endswith('not found.') else 'invalid_input')
        ctx.capacity(triangles=plan['triangle_delta'])
        geometry = row['geometry']
        used = ({part['id'] for key in ('vertices', 'faces', 'uv_islands') for part in geometry[key]} |
                {corner['id'] for face in geometry['faces'] for corner in face['corners']})
        ordinal = 0
        def fresh():
            nonlocal ordinal
            value = ctx.fresh('mesh-component', ordinal)
            ordinal += 1
            if value in used:
                fail('Generated component ID collision; use a fresh request ID.', 'conflict')
            used.add(value)
            return value
        apply(geometry, plan, fresh)
    return handle


HANDLERS = {name: _handler(name, *spec) for name, spec in OPERATORS.items()}
