"""Function headers and continued lines from the shared GDScript lexer."""
from .tokens import tokenize


def statements(tokens):
    """Yield logical lines; strings keep their complete source span."""
    row, depth = [], 0
    for token in tokens:
        if token['kind'] == 'newline':
            if row and not depth and row[-1]['value'] != '\\':
                yield row
                row = []
            continue
        value = token['value']
        if value in ('(', '[', '{'):
            depth += 1
        elif value in (')', ']', '}'):
            depth = max(0, depth-1)
        row.append(token)
    if row:
        yield row


def _after_annotations(row):
    i = 0
    while i+1 < len(row) and row[i]['value'] == '@' and row[i+1]['kind'] == 'identifier':
        i += 2
        if i < len(row) and row[i]['value'] == '(':
            depth = 1
            i += 1
            while depth and i < len(row):
                depth += (row[i]['value'] == '(') - (row[i]['value'] == ')')
                i += 1
    return i


def layout(text):
    """Zero-based header → (name, owning class line); continuations and leading attributes."""
    headers, continued, annotations = {}, set(), {}
    owners = []
    for row in statements(tokenize(text)):
        line = row[0]['line'] - 1
        end = row[-1]['line'] - 1 + row[-1]['value'].count('\n')
        continued.update(range(line+1, end+1))
        column = row[0]['column']
        while owners and owners[-1][0] >= column:
            owners.pop()
        i = _after_annotations(row)
        if i == len(row):
            annotations[end] = line
            continue
        if row[i]['value'] == 'class':
            owners.append((column, line))
            continue
        if row[i]['value'] == 'static':
            i += 1
        if (i+2 < len(row) and row[i]['value'] == 'func' and row[i+1]['kind'] == 'identifier'
                and row[i+2]['value'] == '('):
            headers[line] = (row[i+1]['value'], owners[-1][1] if owners else None)
    return headers, continued, annotations
