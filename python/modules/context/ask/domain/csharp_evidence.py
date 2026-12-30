"""Function-local C# gameplay facts. Keep statements and animation clips separate."""
from python.formats.csharp import METHOD_KINDS, methods
from python.formats.csharp.symbols import TYPES, conditional, container, field, value

from .terms import callee_parts, words

_SKIP = {'comment', 'attribute_list', 'lambda_expression', 'anonymous_method_expression',
         'interpolated_string_expression', 'raw_string_literal', 'character_literal'} | METHOD_KINDS
_PLAY = {'Play', 'PlayBackwards', 'Travel', 'Queue', 'AnimationSetNext'}
_INPUT = {'IsActionPressed', 'IsActionJustPressed', 'IsActionReleased', 'IsActionJustReleased',
          'GetActionStrength', 'IsAction'}
_NODE = {'GetNode', 'GetNodeOrNull'}
_NOISE = {'GrabFocus', 'GrabClickFocus', 'StripEdges', 'SetBlockSignals'}
_LOG = {'Print', 'PrintErr', 'PrintRich', 'PushWarning', 'PushError', 'PrintDebug'}
_LITERALS = {'string_literal', 'verbatim_string_literal'}


def _call(node):
    fn = field(node, 'function')
    if fn.type == 'conditional_access_expression':
        fn = fn.named_children[-1]
    if fn.type in ('member_access_expression', 'member_binding_expression'):
        fn = field(fn)
    if fn.type == 'generic_name':
        fn = fn.named_children[0]
    return value(fn)


def _argument(node, name):
    args = field(node, 'arguments')
    labels = {'name', 'animFrom', 'toNode', 'anim'} if name in _PLAY else {'action', 'path'}
    for i, arg in enumerate(c for c in args.named_children if c.type == 'argument'):
        label = field(arg)
        if (label and value(label) in labels) or (not i and not label):
            return next((c for c in arg.named_children if c != label and c.type != 'comment'), None)
    return None


def _path_words(node):
    """A receiver or clip name may be qualified. Never fold a nested call's arguments into it."""
    parts = set()
    while node and node.type in ('member_access_expression', 'conditional_access_expression'):
        parts.update(words(value(field(node))))
        node = field(node, 'expression') or field(node, 'condition')
    if node and node.type == 'identifier':
        parts.update(words(value(node)))
    return parts


def _ignored(invocation):
    name = _call(invocation)
    if name in _LOG:
        return True
    receiver = _path_words(field(invocation, 'function'))
    if name in ('Write', 'WriteLine') and receiver & {'console', 'debug', 'trace'}:
        return True
    return name in _PLAY and bool(receiver & {'audio', 'sound', 'sfx'})


def _body(node):
    """Walk executable syntax, isolating each direct playback invocation."""
    stack = [node]
    while stack:
        item = stack.pop()
        kind = item.type
        if kind in _SKIP or kind in _LITERALS:
            continue
        if kind == 'invocation_expression':
            name = _call(item)
            if _ignored(item):
                continue
            if name in _PLAY | _INPUT | _NODE:
                arg = _argument(item, name)
                literal = arg and arg.type in _LITERALS
                if name in _PLAY:
                    parts = _path_words(field(item, 'function'))
                    parts.update(words(value(arg)) if literal else _path_words(arg))
                    yield arg or item, parts, 'clip'
                    continue
                if literal:
                    yield arg, words(value(arg)), 'action' if name in _INPUT else 'code'
        if kind == 'identifier' and value(item) not in _NOISE:
            member = item.parent
            external = (member.type in ('member_access_expression', 'member_binding_expression')
                        and field(member) == item and member.parent.type == 'invocation_expression'
                        and value(field(member, 'expression')) not in ('this', 'base'))
            yield item, callee_parts(value(item), external), 'code'
        elif kind == 'prefix_unary_expression' and item.children[0].type == '!':
            yield item, {'not'}, 'code'
        stack.extend(reversed(item.named_children))


def _implemented(body):
    for item in body.named_children:
        if item.type in _SKIP or item.type in ('empty_statement', 'throw_statement', 'throw_expression'):
            continue
        expr = item.named_children[0] if item.type == 'expression_statement' and item.named_children else item
        if expr.type != 'invocation_expression' or not _ignored(expr):
            return True
    return False


def _visual(node):
    owner = container(node, TYPES)
    return bool(owner and any(value(base).split('.')[-1] in ('AnimationPlayer', 'AnimationTree')
                              for group in owner.named_children if group.type == 'base_list'
                              for base in group.named_children))


def _rows(method, body, lines):
    node = method.node
    line = (field(node) or node).start_point.row + 1
    yield line, lines[line-1], words(method.name), 'code'
    params = field(node, 'parameters')
    for part in params.named_children if params else ():
        if part.type == 'parameter' and field(part):
            n = field(part).start_point.row + 1
            yield n, lines[n-1], words(value(field(part))), 'code'
    statements = {}
    for item, parts, role in _body(body):
        n = item.start_point.row + 1
        if role != 'code':
            yield n, lines[n-1], parts, role
        else:
            stmt = container(item, {'expression_statement', 'local_declaration_statement', 'return_statement',
                                    'if_statement', 'arrow_expression_clause', 'block'})
            statements.setdefault((n, stmt.id if stmt else 0), set()).update(parts)
    for (n, _), parts in statements.items():
        yield n, lines[n-1], parts, 'code'


def functions(text):
    data, declarations = methods(text)
    lines = data.decode('utf-8').split('\n')
    for method in declarations:
        node = method.node
        body = field(node, 'body')
        if not body or not _implemented(body):
            continue
        rows = sorted(_rows(method, body, lines), key=lambda row: row[0])
        yield rows[0][0], method.name, _visual(node), rows, conditional(node) or b'#if' in body.text
