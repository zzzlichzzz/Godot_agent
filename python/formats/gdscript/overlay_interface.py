"""ADR-0113: closed inert interface, never a source-code sanitizer or evaluator."""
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


def refused():
    raise AppError('denied', 'Скрипт требует неподдерживаемый интерфейс изоляции. '
                   'Допустимы прямой native extends, простые scalar/vector exports без accessor '
                   'и обычные _on_* обработчики; @tool и script inheritance не запускаются.')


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


def project_interface(raw, native_classes):
    try: text = raw.decode('utf-8-sig')
    except UnicodeError: refused()
    tokens = tokenize(text)
    facts = parse(text)
    if facts['parse_status'] != 'ok' or len(tokens) > 200000: refused()
    parent, base = script_parent(text, '')
    if parent or not base or not IDENT.fullmatch(base) or base not in native_classes: refused()
    # An extends inside a literal/inner class cannot select the native base.
    headers = [index for index, token in enumerate(tokens)
               if token['value'] == 'extends' and token['column'] == 1]
    if len(headers) != 1: refused()
    header = tokens[headers[0]+1:]
    if not header or header[0]['value'] != base or (len(header)>1 and header[1]['kind'] != 'newline'): refused()
    for index, token in enumerate(tokens[:-1]):
        if token['value'] != '@': continue
        annotation = tokens[index+1]['value']
        if annotation == 'tool' or (annotation.startswith('export') and annotation not in ANNOTATIONS): refused()
    output = ['extends '+base]
    positions = {token['end']: index+1 for index, token in enumerate(tokens)}
    for declaration in facts['declarations']:
        if declaration['owner'] != 'script': continue
        name, kind = declaration['name'], declaration['kind']
        if not IDENT.fullmatch(name): refused()
        if kind == 'variable' and declaration.get('is_export'):
            tail = []
            for token in tokens:
                if token['start'] < declaration['end']: continue
                if token['kind'] == 'newline': break
                tail.append(token)
            export_type, value = exported(tail)
            output.append('@export var '+name+': '+export_type+' = '+value)
        elif kind == 'signal':
            output.append('signal '+name+'('+parameters(tokens, positions[declaration['end']])+')')
        elif kind == 'function' and name.startswith('_on_') and not declaration.get('static'):
            output.append('func '+name+'('+parameters(tokens, positions[declaration['end']])+'):\n\tpass')
    return ('\n'.join(output)+'\n').encode('utf-8')
