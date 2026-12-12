"""Closed NodePath export values and native editor filters, without project IO."""
from dataclasses import dataclass
import json

from .overlay_exports import IDENT, inherits, refused


@dataclass(frozen=True)
class NodePathExport:
    name: str
    value: str
    filters: tuple
    line: int


def matches(tail, annotation):
    values = [token['value'] for token in tail]
    return (annotation == 'export_node_path' or values[:2] == [':', 'NodePath']
            or (values[:1] in (['='], [':=']) and values[1:2] in (['^'], ['NodePath'])))


def _string(token):
    if token['kind'] != 'string' or not token.get('closed'): refused('export_default')
    try: value = json.loads(token['value'])
    except (ValueError, UnicodeError): refused('export_default')
    if not isinstance(value, str) or len(value) > 4000: refused('export_default')
    return value


def _filters(tokens, start, annotation):
    # start follows the variable name. Only a single top-level annotation can
    # precede its var, either on the same line or the preceding line.
    keyword = start - 2
    if keyword < 0 or tokens[keyword]['value'] != 'var': refused('export')
    end = keyword
    while end and tokens[end-1]['kind'] == 'newline': end -= 1
    begin = end - 1
    while begin >= 0 and tokens[begin]['kind'] != 'newline' and tokens[begin]['value'] != '@': begin -= 1
    if begin < 0 or tokens[begin]['value'] != '@' or tokens[begin]['column'] != 1: refused('export')
    header = tokens[begin:end]
    values = [token['value'] for token in header]
    if annotation == 'export':
        if values != ['@', 'export']: refused('annotation')
        return ()
    if values[:3] != ['@', 'export_node_path', '('] or values[-1:] != [')']: refused('annotation')
    args = header[3:-1]
    if not args or len(args) > 15 or len(args) % 2 == 0: refused('annotation')
    if any(token['value'] != ',' for token in args[1::2]): refused('annotation')
    filters = tuple(_string(token) for token in args[::2])
    if any(not IDENT.fullmatch(value) for value in filters) or len(set(filters)) != len(filters): refused('annotation')
    return filters


def parse_export(tokens, start, tail, declaration):
    filters = _filters(tokens, start, declaration['export_annotation'])
    values = [token['value'] for token in tail]
    if values[:2] == [':', 'NodePath']:
        value_tokens = tail[2:]
        if not value_tokens:
            return NodePathExport(declaration['name'], '', filters, declaration['line'])
        if value_tokens[0]['value'] != '=': refused('export_default')
    elif values[:1] in (['='], [':=']):
        value_tokens = tail
    else:
        refused('export_type')
    value_tokens = value_tokens[1:]
    values = [token['value'] for token in value_tokens]
    if len(value_tokens) == 2 and values[0] == '^':
        value = _string(value_tokens[1])
    elif len(value_tokens) == 4 and values[:2] == ['NodePath', '('] and values[-1] == ')':
        value = _string(value_tokens[2])
    else:
        refused('export_default')
    # Do not broaden structural_overlay's saved-reference scanner. Only local
    # child values need no traversal, subname or absolute/URI exception.
    if (any(char in value for char in ':\\"') or any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in value)
            or (value not in ('', '.') and any(part in ('', '.', '..') for part in value.split('/')))):
        refused('export_default')
    return NodePathExport(declaration['name'], value, filters, declaration['line'])


def render(member, classes, names):
    if 'NodePath' in names or any(kind in names or not inherits(kind, 'Node', classes) for kind in member.filters):
        refused('export_type', member.name, member.line)
    annotation = ('@export_node_path(' + ', '.join(json.dumps(kind) for kind in member.filters) + ')'
                  if member.filters else '@export')
    return annotation + ' var ' + member.name + ': NodePath = NodePath(' + json.dumps(member.value, ensure_ascii=True) + ')'
