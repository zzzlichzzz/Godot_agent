"""Best-effort GDScript and C# hit locations for the visible result window."""
from itertools import groupby

from python.formats import csharp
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


def _cs_owners(text, lines, wanted, query):
    if len(text) > MAX_LEX_CHARS:
        return {}
    try:
        _, methods = csharp.methods(text)
    except (csharp.ParserUnavailable, csharp.IncompleteSource):
        return {}
    if not methods:
        return {}
    # One label per line. Require all occurrences to lie inside the same method,
    # including on single-line classes and around nested local functions.
    key = query.keys[0]
    owners, active = {}, []
    index = offset = 0
    for number, line in enumerate(lines):
        if number in wanted:
            folded = line.lower() if query.case_insensitive else line
            if len(folded) == len(line):  # case conversion can expand Unicode characters
                start = offset + len(line[:folded.find(key)].encode('utf-8'))
                end = offset + len(line[:folded.rfind(key) + len(key)].encode('utf-8'))
                while index < len(methods) and methods[index].node.start_byte <= start:
                    active.append(methods[index])
                    index += 1
                while active and active[-1].end_byte <= start:
                    active.pop()
                if (active and end <= active[-1].end_byte
                        and (index == len(methods) or methods[index].node.start_byte >= end)):
                    owners[number] = active[-1].name
        offset += len(line.encode('utf-8')) + 1
    return owners


def annotate(text, lines, rows, groups, cs_query=None):
    # A clipped window must not expand into an unbounded list of hidden hits.
    visible = [group[:row['snippet'].count('\n') + 1] for row, group in zip(rows, groups)]
    wanted = {i for group in visible for i in group}
    owners = (_cs_owners(text, lines, wanted, cs_query) if cs_query is not None
              else _owners(text, lines, wanted))
    for row, group in zip(rows, visible):
        if group[0] in owners:
            row['function'] = owners[group[0]]
        if len(group) > 1:
            shown = {line.partition(': ')[0] for line in row['snippet'].split('\n')}
            others = [{'line': i + 1, **({'function': owners[i]} if i in owners else {})}
                      for i in group[1:] if str(i + 1) in shown]
            if others:
                row['other_hits'] = others
