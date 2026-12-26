"""Source-only C# reference facts. Resolution against project declarations is separate."""
from . import spelling, walk
from .symbols import SCOPES, conditional, field, point, qualified, value


NAME_ARGUMENT = {
    'Call': 0, 'CallDeferred': 0, 'Callv': 0, 'HasMethod': 0, 'Set': 0, 'Get': 0, 'SetDeferred': 0,
    'Connect': 0, 'Disconnect': 0, 'IsConnected': 0, 'HasSignal': 0, 'EmitSignal': 0,
    'Callable': 1, 'Signal': 1, 'ToSignal': 1, 'Rpc': 0, 'RpcId': 1,
}


def _literal(node):
    if node.type == 'string_literal':
        return spelling(node)[1:-1], 1
    if node.type == 'verbatim_string_literal':
        return spelling(node)[2:-1], 2
    return '', 0


def _dynamic(node):
    arg = node.parent
    if arg.type != 'argument' or arg.parent.type != 'argument_list':
        return None
    call = arg.parent.parent
    target = field(call, 'function') if call.type == 'invocation_expression' else field(call, 'type')
    name = value(target).rsplit('.', 1)[-1]
    if name not in NAME_ARGUMENT:
        return None
    args = [a for a in arg.parent.named_children if a.type == 'argument']
    return name if args.index(arg) == NAME_ARGUMENT[name] else None


def _receiver(expr):
    parent = expr.parent
    if field(parent) != expr:
        return expr, None
    if parent.type == 'member_access_expression':
        return parent, field(parent, 'expression')
    if parent.type == 'member_binding_expression':
        return parent.parent, field(parent.parent, 'condition')
    return expr, None


def _binding(entry, node, name):
    parent = node.parent
    while parent:
        if parent.type in SCOPES:
            choices = entry['bindings'].get((parent.id, name))
            if choices:
                return next(iter(choices)) if len(choices)==1 else ('', None)
        parent = parent.parent
    return None


def _type_position(node):
    while node.parent and node.parent.type in {'qualified_name', 'nullable_type', 'array_type', 'generic_name'}:
        node = node.parent
    parent = node.parent
    if parent is not None and (field(parent,'type') == node or field(parent,'returns') == node
                               or parent.type in {'type_argument_list','base_list','type_constraint'}):
        return value(node).removeprefix('global::').split('<', 1)[0].rstrip('?[]')
    return ''


def _reference(entry, node):
    if node.parent.type in ('argument', 'attribute_argument') and field(node.parent) == node:
        return None  # The label in Show(value: value) belongs to the callee, not a field.
    if node.start_byte in entry['names'] or node.parent.type in ('namespace_declaration', 'using_directive',
            'file_scoped_namespace_declaration', 'attribute', 'name_colon', 'preproc_if', 'preproc_elif'):
        return None
    name = value(node)
    expr = node.parent if node.parent.type == 'generic_name' else node
    expr, recv = _receiver(expr)
    parent = expr.parent
    if not parent:
        return None
    invocation = parent.type == 'invocation_expression' and field(parent,'function') == expr
    type_position = _type_position(node)
    role = 'type' if type_position else 'call' if invocation else 'member' if recv else 'identifier'
    local = _binding(entry, node, name) if not recv and not type_position else None
    outer = expr
    while outer.parent and outer.parent.type in ('qualified_name', 'alias_qualified_name') and field(outer.parent) == outer:
        outer = outer.parent
    creation = outer.parent.type == 'object_creation_expression' and field(outer.parent, 'type') == outer
    args = field(outer.parent, 'arguments') if creation else field(parent, 'arguments') if invocation else None
    count = sum(c.type == 'argument' for c in args.named_children) if args else None
    receiver = value(recv)
    binding = _binding(entry, node, receiver) if recv and recv.type == 'identifier' else None
    typed = binding[0] if binding else None
    if recv and recv.type == 'object_creation_expression':
        typed = value(field(recv, 'type'))
    return dict(point(entry['data'], node), context=role, name=name, receiver=receiver, typed=typed,
                type_position=type_position, local=local is not None, local_fn=local[1] if local else None,
                count=count, start=node.start_byte, constructor=creation, conditional=conditional(node),
                owner=qualified(node.parent, entry['namespace']))


def bound_type(ref, types):
    """Resolve a receiver against known declarations; aliases and ambiguity stay open."""
    receiver = ref['typed'] if ref['typed'] is not None else ref['receiver']
    receiver = receiver.removeprefix('global::').rstrip('?')
    scope = ref['owner']
    while scope:
        if scope + '.' + receiver in types:
            return scope + '.' + receiver
        scope = scope.rpartition('.')[0]
    if receiver in types:
        return receiver
    choices = {item for item in types if item.endswith('.' + receiver)}
    return next(iter(choices)) if len(choices) == 1 else None


def references(entry, names, root=None):
    """Limit work and memory to the requested spellings. Ignore comments and arbitrary strings."""
    for node in walk(root or entry['root']):
        if node.type == 'identifier' and value(node) in names:
            ref = _reference(entry, node)
            if ref:
                yield ref
        elif node.type in ('string_literal', 'verbatim_string_literal'):
            text, prefix = _literal(node)
            if text not in names:
                continue
            api = _dynamic(node)
            if api:
                location = point(entry['data'], node)
                location['column'] += prefix
                yield dict(location, name=text, context='string', api=api)
