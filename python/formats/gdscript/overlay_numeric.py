"""ADR-0149: closed numeric defaults, without evaluating GDScript expressions."""
import math
import re

from .overlay_exports import refused


PHYSICS = frozenset({'export_flags_2d_physics', 'export_flags_3d_physics'})
_DECIMAL = r'[0-9]+(?:\.[0-9]+)?'
_RANGE = re.compile(r'@export_range[ \t]*\([ \t]*[+-]?' + _DECIMAL +
                    r'(?:[ \t]*,[ \t]*[+-]?' + _DECIMAL + r'){1,2}[ \t]*\)')
_MASK = re.compile(r'0x[0-9a-fA-F]{1,8}|[0-9]{1,10}')


def _source(text, tokens):
    # Numbers span several lexer tokens. Joining token values would turn
    # invalid input such as `0xFF FF` into a different, valid default.
    if not tokens or tokens[-1]['end'] - tokens[0]['start'] > 128:
        refused('export_default')
    return text[tokens[0]['start']:tokens[-1]['end']]


def _header(text, tokens, start, annotation):
    keyword = start - 2
    if keyword < 0 or tokens[keyword]['value'] != 'var': refused('export')
    end = keyword
    while end and tokens[end-1]['kind'] == 'newline': end -= 1
    if end < keyword and tokens[keyword]['column'] != 1: refused('export')
    begin = end
    while begin and tokens[begin-1]['kind'] != 'newline': begin -= 1
    if begin == end or tokens[begin]['column'] != 1: refused('annotation')
    header = _source(text, tokens[begin:end])
    if annotation == 'export_range':
        if not _RANGE.fullmatch(header): refused('annotation')
    elif header != '@' + annotation:
        refused('annotation')


def _initializer(tail):
    kind = None
    if len(tail) >= 2 and tail[0]['value'] == ':':
        kind = tail[1]['value']
        if kind not in ('int', 'float'): refused('export_default')
        tail = tail[2:]
    if not tail or tail[0]['value'] not in (('=',) if kind else ('=', ':=')):
        refused('export_default')
    return kind, tail[1:]


def physics_export(text, tokens, start, tail, annotation, name):
    _header(text, tokens, start, annotation)
    if [token['value'] for token in tail] == [':', 'int']:
        value = 0
    else:
        kind, initializer = _initializer(tail)
        source = _source(text, initializer)
        if kind == 'float' or not _MASK.fullmatch(source): refused('export_default')
        value = int(source, 16 if source.startswith('0x') else 10)
        if value > 0xFFFFFFFF: refused('export_default')
    return f'@{annotation} var {name}: int = {value}'


def _checked(value, kind=None):
    if isinstance(value, int):
        if not -(2**63) < value < 2**63: refused('export_default')
        return float(value) if kind == 'float' else value
    if kind == 'int' or not math.isfinite(value): refused('export_default')
    return value


def _short_decimal(source):
    # Both the significand and the power of ten must be exact in binary64.
    return 'e' not in source and len(source.lstrip('+-').replace('.', '')) <= 15


def _number(text, tokens, kind=None):
    source = _source(text, tokens)
    if not re.fullmatch(r'[+-]?' + _DECIMAL, source): refused('export_default')
    if ('.' in source or kind == 'float') and not _short_decimal(source): refused('export_default')
    return _checked(float(source) if '.' in source else int(source), kind)


def constant_export(text, tokens, start, tail, annotation, constants, counts):
    """Return None for ordinary literals, handled by the existing renderer."""
    if annotation not in ('export', 'export_range'): return None
    offset = 3 if len(tail) >= 3 and tail[0]['value'] == ':' else 1
    if len(tail) <= offset or tail[offset]['value'] not in constants: return None
    _header(text, tokens, start, annotation)
    kind, expression = _initializer(tail)
    name = expression[0]['value']
    pos = constants[name]
    if counts[name] != 1 or tokens[pos-2]['value'] != 'const' or tokens[pos-2]['column'] != 1:
        refused('declaration')
    end = pos
    while end < len(tokens) and tokens[end]['kind'] != 'newline': end += 1
    declared, initializer = _initializer(tokens[pos:end])
    value = _number(text, initializer, declared)
    if len(expression) > 1:
        operator = expression[1]['value']
        if operator not in ('+', '-'): refused('export_default')
        delta = _number(text, expression[2:])
        result = _checked(value + delta if operator == '+' else value - delta, kind)
        # Re-parsing a long rounded decimal in Godot can change the last bit.
        # Let its constant folder combine two freshly rendered primitive numbers.
        if isinstance(result, float) and not _short_decimal(str(result)):
            sign = ' + ' if operator == '+' else ' - '
            return 'float', str(value) + sign + str(delta)
    else:
        # An explicit float export can convert an integer literal directly,
        # including values too large to round-trip through float text.
        if kind == 'float' and isinstance(value, int) and not _short_decimal(str(value)):
            return 'float', str(value)
        result = _checked(value, kind)
    return ('float' if isinstance(result, float) else 'int'), str(result)
