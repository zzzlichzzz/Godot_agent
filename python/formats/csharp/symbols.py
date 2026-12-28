"""Syntactic declarations from one C# source. No type loading or compiler evaluation."""
from . import IncompleteSource, METHOD_KINDS, _span, method_name, parse, spelling, walk


TYPES = {'class_declaration', 'struct_declaration', 'interface_declaration', 'record_declaration'}
MEMBERS = {'property_declaration': 'variable', 'enum_declaration': 'enum',
           'enum_member_declaration': 'enum_member', 'event_declaration': 'signal'}
NAMED = TYPES | METHOD_KINDS | MEMBERS.keys() | {
    'delegate_declaration', 'parameter', 'parameter_list', 'variable_declarator', 'type_parameter',
    'declaration_pattern', 'declaration_expression', 'catch_declaration', 'tuple_element',
    'foreach_statement', 'implicit_parameter',
}
SCOPES = METHOD_KINDS | TYPES | {
    'lambda_expression', 'anonymous_method_expression', 'accessor_declaration', 'block', 'foreach_statement',
    'for_statement', 'using_statement', 'catch_clause', 'switch_section', 'local_function_statement',
}


def field(node, key='name'):
    return node.child_by_field_name(key) if node else None


def value(node):
    return spelling(node).lstrip('@') if node else ''


def container(node, kinds):
    current = node.parent
    while current is not None and current.type not in kinds:
        current = current.parent
    return current


def conditional(node):
    return container(node, {'preproc_if', 'preproc_else', 'preproc_elif'}) is not None


def point(data, node):
    """Match Godot and the other source tools: 1-based Unicode, not byte columns."""
    line, offset = node.start_point
    return {'line': line + 1, 'column': 1 + len(data[node.start_byte-offset:node.start_byte].decode('utf-8'))}


def modifier(node, word):
    return any(c.type == 'modifier' and value(c) == word for c in node.named_children)


def type_name(node):
    count = next((c.named_child_count for c in node.named_children if c.type == 'type_parameter_list'), 0)
    return value(field(node)) + ('`' + str(count) if count else '')


def qualified(node, namespace):
    parts = []
    while node is not None:
        if node.type in TYPES or node.type == 'enum_declaration':
            parts.append(type_name(node))
        elif node.type == 'namespace_declaration':
            parts.append(value(field(node)))
        node = node.parent
    if namespace:
        parts.append(namespace)
    return '.'.join(reversed(parts))


def _arity(node):
    params = field(node, 'parameters')
    if not params or any(c.type == 'params' or c.type.startswith('preproc_') for c in params.children):
        return None
    items = [c for c in params.named_children if c.type == 'parameter']
    if any(modifier(p, 'this') for p in items):
        return None
    return sum(not any(c.type == '=' for c in p.children) for p in items), len(items)


def _symbol(node, name):
    kind = node.type
    if kind in TYPES:
        return 'class_name', name
    if kind in METHOD_KINDS:
        return 'function', method_name(node).lstrip('@')
    if kind in MEMBERS:
        return MEMBERS[kind], name
    if kind == 'delegate_declaration':
        attrs = (value(field(a)).split('.')[-1] for child in node.named_children if child.type == 'attribute_list'
                 for a in child.named_children if a.type == 'attribute')
        if name.endswith('EventHandler') and any(attr in ('Signal', 'SignalAttribute') for attr in attrs):
            return 'signal', name[:-len('EventHandler')]
        return 'class_name', name
    if kind == 'variable_declarator':
        parent = node.parent.parent
        if parent.type == 'event_field_declaration':
            return 'signal', name
        if parent.type == 'field_declaration':
            return ('constant' if modifier(parent, 'const') else 'variable'), name
    return None, name


def _declared_type(node):
    if node.type == 'variable_declarator':
        declared = value(field(node.parent, 'type'))
        if declared == 'var':
            return next((value(field(c, 'type')) for c in node.named_children
                         if c.type == 'object_creation_expression'), '')
        return declared
    return value(field(node, 'type'))


def _identifier(node):
    if node.type == 'implicit_parameter':
        return node
    if node.type == 'foreach_statement':
        left = field(node, 'left')
        return left if left and left.type == 'identifier' else None
    if node.type in ('operator_declaration', 'conversion_operator_declaration'):
        return next((c for c in node.children if c.type == 'operator'), None)
    return field(node)


def _alias(node, aliases):
    name = field(node)
    if not name:
        return
    scope = container(node, {'compilation_unit', 'declaration_list'})
    target = next(c for c in reversed(node.named_children) if c.type != 'comment')
    if not scope:
        return
    table = aliases.setdefault(scope.id, {})
    key = value(name)
    # A conditional or repeated alias cannot disambiguate a call.
    if conditional(node) or key in table or target.type not in ('identifier', 'qualified_name', 'alias_qualified_name'):
        table[key] = None
    else:
        table[key] = (value(target), qualified(scope, ''))


def index(text, path):
    """Index type/member declarations, recording shadowing separately from visible members."""
    data, root = parse(text)
    if root.has_error:
        raise IncompleteSource
    namespace = next((value(field(c)) for c in root.named_children if c.type == 'file_scoped_namespace_declaration'), '')
    names, declarations, bindings, aliases = set(), [], {}, {}
    for node in walk(root):
        if node.type == 'using_directive':
            _alias(node, aliases)
        if node.type not in NAMED:
            continue
        name = _identifier(node)
        if not name:
            continue
        names.add(name.start_byte)
        kind, symbol = _symbol(node, value(name))
        local_function = node.type == 'local_function_statement'
        if kind is None or local_function:
            enclosing = node if node.type == 'foreach_statement' else container(node, SCOPES)
            if enclosing and node.type != 'tuple_element':
                key = (enclosing.id, symbol)
                bindings.setdefault(key, set()).add((_declared_type(node), node.start_byte if local_function else None))
            if kind is None:
                continue
        owner = qualified(node.parent, namespace)
        declaration = dict(name=symbol, kind=kind, owner=owner, path=path, node=node, conditional=conditional(node),
                           type=_declared_type(node), partial=modifier(node, 'partial'), **point(data, name))
        if kind in ('class_name','enum'):
            declaration['qualified'] = '.'.join(filter(None, (owner, type_name(node))))
        if kind == 'function':
            declaration.update(method=_span(data, node), arity=_arity(node), local=local_function)
        declarations.append(declaration)
    return dict(path=path, data=data, root=root, namespace=namespace, names=names, aliases=aliases,
                declarations=declarations, bindings=bindings)
