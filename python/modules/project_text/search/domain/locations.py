"""Best-effort GDScript hit locations; avoid attributing text inside literals to fake declarations."""
from itertools import groupby

from python.formats.gdscript.tokens import tokenize


# An optional hint must not require materializing millions of tokens for generated scripts.
MAX_LEX_CHARS = 256 * 1024


def _declaration(tokens):
    if tokens and tokens[0]['value'] == 'static':
        tokens = tokens[1:]
    if (len(tokens) >= 3 and tokens[0]['value'] == 'func'
            and tokens[1]['kind'] == 'identifier' and tokens[2]['value'] == '('):
        return tokens[1]['value']
    return None


def _owners(text, lines, wanted):
    if len(text) > MAX_LEX_CHARS or '\\\n' in text or '\\\r\n' in text:
        return {}
    tokens = tokenize(text)
    if any(not token.get('closed', True) for token in tokens):
        return {}
    code = (token for token in tokens if token['kind'] != 'newline')
    statements = {number - 1: list(row) for number, row in groupby(code, lambda tok: tok['line'])}
    owners = {}
    indent = literal_end = -1
    name = pending = None
    stack = []
    pairs = {')': '(', ']': '[', '}': '{'}
    for number, line in enumerate(lines):
        row = statements.get(number, ())
        if number > literal_end and not stack and line.strip():
            width = len(line) - len(line.lstrip(' \t'))
            if width <= indent:
                name = pending = None
            if name is None:
                pending = _declaration(row)
                if pending:
                    indent = width
                    first = number
        for token in row:
            value = token['value']
            if token['kind'] == 'string':
                literal_end = number + value.count('\n')
            elif value in ('(', '[', '{'):
                stack.append(value)
            elif value in pairs:
                if not stack or stack.pop() != pairs[value]:
                    return {}
            elif value == ':' and pending and not stack:
                name, pending = pending, None
                for index in range(first, number + 1):
                    if index in wanted:
                        owners[index] = name
        if name and number in wanted:
            owners[number] = name
        if not stack:
            pending = None
    return {} if stack else owners


def annotate(text, lines, rows, groups):
    # A clipped window must not expand into an unbounded list of hidden hits.
    visible = [group[:row['snippet'].count('\n') + 1] for row, group in zip(rows, groups)]
    owners = _owners(text, lines, {i for group in visible for i in group})
    for row, group in zip(rows, visible):
        if group[0] in owners:
            row['function'] = owners[group[0]]
        if len(group) > 1:
            shown = {line.partition(': ')[0] for line in row['snippet'].split('\n')}
            others = [{'line': i + 1, **({'function': owners[i]} if i in owners else {})}
                      for i in group[1:] if str(i + 1) in shown]
            if others:
                row['other_hits'] = others
