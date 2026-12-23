"""ADR-0113/0136: closed inert interface, never a source-code sanitizer or evaluator."""
from collections import Counter
import json
import math
import re

from python.kernel.errors import AppError
from .declarations import parse
from .overlay_exports import NativeExport, default_resource, inherits as _inherits, native_export, refused, render_native
from . import overlay_nodepaths, overlay_numeric
from .parent import script_parent
from .tokens import tokenize

IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')
NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z')
ARITY = {'Vector2': 2, 'Vector2i': 2, 'Vector3': 3, 'Vector3i': 3, 'Color': 4}
DEFAULT = {'bool': 'false', 'int': '0', 'float': '0.0', 'String': '""', 'StringName': '&""',
           **{key: key+'('+', '.join(['0']*size)+')' for key, size in ARITY.items()},
           'Color': 'Color(0, 0, 0, 1)'}
ANNOTATIONS = {'export', 'export_range', 'export_enum', 'export_flags', 'export_storage', 'export_node_path'} | overlay_numeric.PHYSICS
_PRELOAD_PATH = re.compile(r'"res://([^"\\\r\n]+\.gd)"\Z')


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
    if parent or not base or not IDENT.fullmatch(base): refused('native_base')
    # An extends inside a literal/inner class cannot select the native base.
    headers = [index for index, token in enumerate(tokens)
               if token['value'] == 'extends' and token['column'] == 1]
    if len(headers) != 1: refused('native_base')
    header = tokens[headers[0]+1:]
    if not header or header[0]['value'] != base or (len(header)>1 and header[1]['kind'] != 'newline'): refused('native_base')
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
        if facts['parse_status'] != 'ok': refused('syntax')
        self.base = _direct_base(text, tokens)
        nodepath_annotations = 0
        physics_annotations = 0
        for index, token in enumerate(tokens[:-1]):
            if token['value'] != '@': continue
            annotation = tokens[index+1]['value']
            if annotation == 'tool': refused('tool', line=token['line'])
            if annotation.startswith('export') and annotation not in ANNOTATIONS: refused('annotation', line=token['line'])
            if annotation == 'export_node_path': nodepath_annotations += 1
            if annotation in overlay_numeric.PHYSICS: physics_annotations += 1
        positions = {token['end']: index+1 for index, token in enumerate(tokens)}
        self.members = []  # Canonical lines or typed native declarations, never retained expressions.
        declarations = [item for item in facts['declarations'] if item['owner'] == 'script']
        counts = Counter(item['name'] for item in declarations)
        self.names = set(counts)
        prior_constants = {}
        constants, used = [], set()
        for declaration in declarations:
            name, kind = declaration['name'], declaration['kind']
            if not IDENT.fullmatch(name): refused()
            start = positions[declaration['end']]
            if kind == 'variable' and declaration.get('is_export'):
                tail = _tail(tokens, start)
                try:
                    if counts[name] != 1: refused('declaration')
                    annotation = declaration['export_annotation']
                    typed = len(tail) >= 2 and tail[0]['value'] == ':' and tail[1]['kind'] == 'identifier'
                    if annotation in overlay_numeric.PHYSICS:
                        self.members.append(overlay_numeric.physics_export(text, tokens, start, tail, annotation, name))
                        physics_annotations -= 1
                    elif overlay_nodepaths.matches(tail, annotation):
                        self.members.append(overlay_nodepaths.parse_export(tokens, start, tail, declaration))
                    elif typed and tail[1]['value'] not in DEFAULT:
                        prefix = start-3
                        while prefix >= 0 and tokens[prefix]['kind'] == 'newline': prefix -= 1
                        if (declaration['export_annotation'] != 'export' or prefix < 1
                                or tokens[prefix]['value'] != 'export' or tokens[prefix-1]['value'] != '@'
                                or tokens[prefix-1]['column'] != 1): refused('export')
                        member = native_export(tail, declaration)
                        self.members.append(member)
                        if member.path is None: used.add(member.kind)
                    else:
                        numeric = overlay_numeric.constant_export(text, tokens, start, tail, annotation, prior_constants, counts)
                        export_type, value = numeric or exported(tail)
                        self.members.append('@export var '+name+': '+export_type+' = '+value)
                except AppError as error:
                    refused(error.details.get('isolation_reason', 'export'), name, declaration['line'])
            elif kind == 'constant':
                constants.append((name, start))
                prior_constants[name] = start
            elif kind == 'signal':
                self.members.append('signal '+name+'('+parameters(tokens, start)+')')
            elif kind == 'function' and name.startswith('_on_') and not declaration.get('static'):
                self.members.append('func '+name+'('+parameters(tokens, start)+'):\n\tpass')
        if physics_annotations: refused('annotation')
        if nodepath_annotations != sum(isinstance(member, overlay_nodepaths.NodePathExport) and bool(member.filters)
                                       for member in self.members): refused('annotation')
        self.aliases = _preload_aliases(tokens, constants, used)
        self.type_dependencies = frozenset(self.aliases.values())
        self.resource_dependencies = frozenset(member.path for member in self.members
                                                if isinstance(member, NativeExport) and member.path is not None)

    @property
    def node_port_aliases(self):
        return {member.name: 'res://' + self.aliases[member.kind] for member in self.members
                if isinstance(member, NativeExport) and member.kind in self.aliases}

    def resource_inputs(self, native_classes, snapshot):
        return {member.path: default_resource(member, snapshot[member.path], native_classes)
                for member in self.members if isinstance(member, NativeExport) and member.path is not None}

    def render(self, native_classes, snapshot, type_bases):
        if self.base not in native_classes or self.base in self.names: refused('native_base')
        # Resolve exact, guarded type sources once. Only native class names are emitted.
        for path in self.type_dependencies:
            if path not in type_bases:
                type_bases[path] = _direct_base(*_tokenized(snapshot[path]))
        output = ['extends '+self.base]
        for member in self.members:
            if isinstance(member, str):
                output.append(member)
            elif isinstance(member, overlay_nodepaths.NodePathExport):
                output.append(overlay_nodepaths.render(member, native_classes, self.names))
            else:
                kind = member.kind
                if kind in self.names and kind not in self.aliases: refused('declaration', member.name, member.line)
                base = type_bases[self.aliases[kind]] if kind in self.aliases else kind
                if kind in self.aliases and not _is_node(base, native_classes):
                    refused('export_type', member.name, member.line)
                output.append(render_native(member, base, native_classes))
        return ('\n'.join(output)+'\n').encode('utf-8')


def project_interface(raw):
    """Expose exact type-only inputs before rendering, without doing any IO."""
    return _Interface(raw)


def _saved_slots(raw, root_type, slots, native_classes):
    """ADR-0141/0146: only witnessed fields, never the tool script's full interface."""
    text, tokens = _tokenized(raw)
    facts = parse(text)
    if facts['parse_status'] != 'ok': refused()
    base = _direct_base(text, tokens)
    if not _inherits(root_type, base, native_classes) or not _inherits(base, 'Node', native_classes): refused()
    positions = {token['end']: index+1 for index, token in enumerate(tokens)}
    declarations = [item for item in facts['declarations'] if item['owner'] == 'script']
    rendered = ['extends ' + base]
    for name, (category, saved_type) in sorted(slots.items()):
        matches = [item for item in declarations if item['name'] == name]
        if not IDENT.fullmatch(name) or len(matches) != 1: refused()
        declaration = matches[0]
        if (declaration['kind'] != 'variable' or not declaration.get('is_export')
                or declaration['export_annotation'] != 'export'): refused()
        start = positions[declaration['end']]
        tail = _tail(tokens, start)
        # The annotation itself must be a top-level plain @export, not a token
        # following a statement, inner class or a project type shadowing ClassDB.
        prefix = start-3
        while prefix >= 0 and tokens[prefix]['kind'] == 'newline': prefix -= 1
        if (prefix < 1 or tokens[prefix]['value'] != 'export' or tokens[prefix-1]['value'] != '@'
                or tokens[prefix-1]['column'] != 1): refused()
        if any(item['name'] in (base, saved_type) for item in declarations): refused()
        if category == 'scalar':
            if saved_type not in ('bool', 'float', 'int') or len(tail) > 64: refused()
            # Never copy the initializer. Even an omitted default affects what
            # PackedScene.pack considers an override, so use the declared one.
            try:
                kind, value = exported(tail)
            except (AppError, ValueError, OverflowError):
                refused('export', name, declaration['line'])
            if kind != saved_type or (kind == 'int' and not -(2**63) <= int(value) < 2**63):
                refused('export_type', name, declaration['line'])
            rendered.append('@export var ' + name + ': ' + kind + ' = ' + value)
            continue
        if category != 'resource' or len(tail) != 2 or tail[0]['value'] != ':' or tail[1]['kind'] != 'identifier': refused()
        kind = tail[1]['value']
        if any(item['name'] == kind for item in declarations): refused()
        if (not _inherits(kind, 'Resource', native_classes) or _inherits(kind, 'Script', native_classes)
                or not _inherits(saved_type, kind, native_classes)
                or _inherits(saved_type, 'Script', native_classes)): refused()
        rendered.append('@export var ' + name + ': ' + kind + ' = null')
    return ('\n'.join(rendered) + '\n').encode('utf-8')


project_interface.saved_slots = _saved_slots
