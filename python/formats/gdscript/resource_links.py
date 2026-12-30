"""Direct GDScript loaders and path-based inheritance, without evaluating expressions."""
from .parent import exact_string_value
from .tokens import tokenize


def resource_links(text):
    """A computed first argument is one dynamic link. Ignore other receivers."""
    if 'load' not in text and 'extends' not in text:
        return
    tokens = [t for t in tokenize(text) if t['kind'] != 'newline']
    if any(not t.get('closed', True) for t in tokens):
        raise ValueError('incomplete string')
    values = [token['value'] for token in tokens]
    for i, token in enumerate(tokens):
        name = values[i]
        if name == 'extends' and i + 1 < len(tokens) and tokens[i+1]['kind'] == 'string':
            yield token['line'], name, exact_string_value(values[i+1])
            continue
        if name not in ('load', 'preload', 'load_threaded_request', 'load_threaded_get'):
            continue
        if i + 1 == len(tokens) or values[i+1] != '(':
            continue
        if i and values[i-1] == '.':
            if i < 2 or values[i-2] != 'ResourceLoader' or (i >= 3 and values[i-3] == '.') or name == 'preload':
                continue
            name = 'ResourceLoader.' + name
        elif name not in ('load', 'preload') or (i and values[i-1] == 'func'):
            continue
        target = None
        if i + 3 < len(tokens) and tokens[i+2]['kind'] == 'string' and values[i+3] in (')', ','):
            target = exact_string_value(values[i+2])
        yield token['line'], name, target
