"""ADR-0113/0136: closed inert interface, never a source-code sanitizer or evaluator."""
import json
import math
import re

from python.kernel.errors import AppError
from .declarations import parse
from .parent import script_parent
from .tokens import tokenize

IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')
NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z')
ARITY = {'Vector2': 2, 'Vector2i': 2, 'Vector3': 3, 'Vector3i': 3, 'Color': 4}
DEFAULT = {'bool': 'false', 'int': '0', 'float': '0.0', 'String': '""', 'StringName': '&""',
           **{key: key+'('+', '.join(['0']*size)+')' for key, size in ARITY.items()},
           'Color': 'Color(0, 0, 0, 1)'}
ANNOTATIONS = {'export', 'export_range', 'export_enum', 'export_flags', 'export_storage'}
_PRELOAD_PATH = re.compile(r'"res://([^"\\\r\n]+\.gd)"\Z')


def refused():
    raise AppError('denied', 'Скрипт требует неподдерживаемый интерфейс изоляции. '
                   'Допустимы прямой native extends, простые scalar/vector exports, ссылки на Node без default '
                   'или с null (в том числе через прямой preload-алиас) и обычные _on_* обработчики. '
                   'Accessor, @tool и script inheritance не поддерживаются.')


def literal(source):
    """Return canonical GDScript bytes from values, not copied expression text."""
    source = source.strip()
    if source in ('true', 'false'):
        return 'bool', source
    if NUMBER.fullmatch(source):
        value = float(source) if any(char in source for char in '.eE') else int(source)
        if not math.isfinite(value): refused()
        return ('float' if isinstance(value, float) else 'int'), json.dumps(value)
    if source.startswith('"'):
        try: value = json.loads(source)
        except (ValueError, UnicodeError): refused()
        if not isinstance(value, str) or len(value) > 4000: refused()
        return 'String', json.dumps(value, ensure_ascii=True)
    match = re.fullmatch(r'(Vector[23]i?|Color)\(([^()]*)\)', source)
    if match and match[1] in ARITY:
        args = match[2].split(',')
        if len(args) != ARITY[match[1]]: refused()
        numbers = [literal(arg) for arg in args]
        if any(kind not in ('float', 'int') for kind, _ in numbers): refused()
        return match[1], match[1]+'('+', '.join(value for _, value in numbers)+')'
    refused()


def _node_type(tail):
    values = [token['value'] for token in tail]
    if (len(tail) >= 2 and values[0] == ':' and tail[1]['kind'] == 'identifier'
            and IDENT.fullmatch(values[1]) and values[2:] in ([], ['=', 'null'])):
        return values[1]
    return None


def _is_node(kind, classes):
    seen = set()
    while isinstance(kind, str) and kind in classes and kind not in seen:
        if kind == 'Node': return True
        seen.add(kind)
        record = classes[kind]
        kind = record.get('inherits') if isinstance(record, dict) else None
    return False


def exported(tail):
    source = ''.join(token['value'] for token in tail)
    match = re.fullmatch(r'(?::([A-Za-z_][A-Za-z0-9_]*))?(?:(:=|=)(.+))?', source)
    if not match: refused()
    kind, assignment, value = match.groups()
    if kind and kind not in DEFAULT: refused()
    if value is None:
        if not kind: refused()
        return kind, DEFAULT[kind]
    inferred, rendered = literal(value)
    if kind == 'float' and inferred == 'int': rendered = json.dumps(float(rendered))
    elif kind == 'StringName' and inferred == 'String': rendered = '&'+rendered
    elif kind is not None and kind != inferred: refused()
    return kind or inferred, rendered


def parameters(tokens, start):
    """Preserve arity/default positions, never types or default expressions."""
    if start >= len(tokens) or tokens[start]['value'] != '(': return ''
    stack = []; args = []; current = []
    pairs = {')': '(', ']': '[', '}': '{'}
    for token in tokens[start:]:
        value = token['value']
        if value in ('(', '[', '{'):
            stack.append(value)
        elif value in pairs:
            if not stack or stack.pop() != pairs[value]: refused()
            if not stack:
                if current: args.append(current)
                break
        if len(stack) == 1 and value == ',':
            if not current: refused()
            args.append(current); current = []
        elif len(stack) > 1 or (stack and token is not tokens[start]):
            current.append(token)
    else: refused()
    if len(args) > 64: refused()
    result = []
    optional = False
    for index, arg in enumerate(args):
        if arg[0]['kind'] != 'identifier' or not IDENT.fullmatch(arg[0]['value']): refused()
        default = any(token['value'] in ('=', ':=') for token in arg)
        if optional and not default: refused()
        optional = default
        result.append('_p'+str(index)+(' = null' if default else ''))
    return ', '.join(result)


def _tokenized(raw):
    try: text = raw.decode('utf-8-sig')
    except UnicodeError: refused()
    tokens = tokenize(text)
    if len(tokens) > 200000: refused()
    return text, tokens


def _direct_base(text, tokens):
    parent, base = script_parent(text, '')
    if parent or not base or not IDENT.fullmatch(base): refused()
    # An extends inside a literal/inner class cannot select the native base.
    headers = [index for index, token in enumerate(tokens)
               if token['value'] == 'extends' and token['column'] == 1]
    if len(headers) != 1: refused()
    header = tokens[headers[0]+1:]
    if not header or header[0]['value'] != base or (len(header)>1 and header[1]['kind'] != 'newline'): refused()
    return base


def _tail(tokens, start):
    end = start
    while end < len(tokens) and tokens[end]['kind'] != 'newline': end += 1
    return tokens[start:end]


def _preload_aliases(tokens, constants, used):
    aliases = {}
    for name, start in constants:
        if name not in used: continue
        keyword = tokens[start-2]
        tail = _tail(tokens, start)
        values = [token['value'] for token in tail]
        if (keyword['value'] != 'const' or keyword['column'] != 1 or name in aliases or len(values) != 5
                or values[:3] != ['=', 'preload', '('] or values[4] != ')' or tail[3]['kind'] != 'string'):
            refused()
        path = _PRELOAD_PATH.fullmatch(values[3])
        if not path: refused()
        aliases[name] = path[1]
    return aliases


class _Interface:
    def __init__(self, raw):
        text, tokens = _tokenized(raw)
        facts = parse(text)
        if facts['parse_status'] != 'ok': refused()
        self.base = _direct_base(text, tokens)
        for index, token in enumerate(tokens[:-1]):
            if token['value'] != '@': continue
            annotation = tokens[index+1]['value']
            if annotation == 'tool' or (annotation.startswith('export') and annotation not in ANNOTATIONS): refused()
        positions = {token['end']: index+1 for index, token in enumerate(tokens)}
        self.members = []  # Canonical source lines or (name, declared Node type), never retained tokens.
        constants, used = [], set()
        for declaration in facts['declarations']:
            if declaration['owner'] != 'script': continue
            name, kind = declaration['name'], declaration['kind']
            if not IDENT.fullmatch(name): refused()
            start = positions[declaration['end']]
            if kind == 'variable' and declaration.get('is_export'):
                tail = _tail(tokens, start)
                node = _node_type(tail) if declaration['export_annotation'] == 'export' else None
                if node and node not in DEFAULT:
                    self.members.append((name, node))
                    used.add(node)
                else:
                    export_type, value = exported(tail)
                    self.members.append('@export var '+name+': '+export_type+' = '+value)
            elif kind == 'constant':
                constants.append((name, start))
            elif kind == 'signal':
                self.members.append('signal '+name+'('+parameters(tokens, start)+')')
            elif kind == 'function' and name.startswith('_on_') and not declaration.get('static'):
                self.members.append('func '+name+'('+parameters(tokens, start)+'):\n\tpass')
        self.aliases = _preload_aliases(tokens, constants, used)
        self.type_dependencies = frozenset(self.aliases.values())

    @property
    def node_port_aliases(self):
        return {name: 'res://' + self.aliases[kind] for name, kind in
                (member for member in self.members if isinstance(member, tuple)) if kind in self.aliases}

    def render(self, native_classes, snapshot, type_bases):
        if self.base not in native_classes: refused()
        # Resolve exact, guarded type sources once. Only native class names are emitted.
        for path in self.type_dependencies:
            if path not in type_bases:
                type_bases[path] = _direct_base(*_tokenized(snapshot[path]))
        output = ['extends '+self.base]
        for member in self.members:
            if isinstance(member, str):
                output.append(member)
            else:
                name, kind = member
                base = type_bases[self.aliases[kind]] if kind in self.aliases else kind
                if not _is_node(base, native_classes): refused()
                output.append('@export var '+name+': '+base+' = null')
        return ('\n'.join(output)+'\n').encode('utf-8')


def project_interface(raw):
    """Expose exact type-only inputs before rendering, without doing any IO."""
    return _Interface(raw)


def _inherits(kind, base, classes):
    seen = set()
    while isinstance(kind, str) and kind in classes and kind not in seen:
        if kind == base: return True
        seen.add(kind)
        record = classes[kind]
        kind = record.get('inherits') if isinstance(record, dict) else None
    return False


def _resource_slots(raw, root_type, slots, native_classes):
    """Only named saved native Resource slots, never the tool script's full interface."""
    text, tokens = _tokenized(raw)
    facts = parse(text)
    if facts['parse_status'] != 'ok': refused()
    base = _direct_base(text, tokens)
    if not _inherits(root_type, base, native_classes) or not _inherits(base, 'Node', native_classes): refused()
    positions = {token['end']: index+1 for index, token in enumerate(tokens)}
    declarations = [item for item in facts['declarations'] if item['owner'] == 'script']
    rendered = ['extends ' + base]
    for name, resource_type in sorted(slots.items()):
        matches = [item for item in declarations if item['name'] == name]
        if not IDENT.fullmatch(name) or len(matches) != 1: refused()
        declaration = matches[0]
        if (declaration['kind'] != 'variable' or not declaration.get('is_export')
                or declaration['export_annotation'] != 'export'): refused()
        start = positions[declaration['end']]
        tail = _tail(tokens, start)
        if len(tail) != 2 or tail[0]['value'] != ':' or tail[1]['kind'] != 'identifier': refused()
        kind = tail[1]['value']
        # The annotation itself must be a top-level plain @export, not a token
        # following a statement, inner class or a project type shadowing ClassDB.
        prefix = start-3
        while prefix >= 0 and tokens[prefix]['kind'] == 'newline': prefix -= 1
        if (prefix < 1 or tokens[prefix]['value'] != 'export' or tokens[prefix-1]['value'] != '@'
                or tokens[prefix-1]['column'] != 1): refused()
        if any(item['name'] in (base, kind, resource_type) for item in declarations): refused()
        if (not _inherits(kind, 'Resource', native_classes) or _inherits(kind, 'Script', native_classes)
                or not _inherits(resource_type, kind, native_classes)
                or _inherits(resource_type, 'Script', native_classes)): refused()
        rendered.append('@export var ' + name + ': ' + kind + ' = null')
    return ('\n'.join(rendered) + '\n').encode('utf-8')


project_interface.resource_slots = _resource_slots
