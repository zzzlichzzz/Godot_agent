"""Adapt shared project guidance to the tools actually exposed over MCP."""


def instructions(base):
    old = ('{"action":"edit_project_settings","operations":'
           '[{"op":"remove_autoload","name":"ExactName"}]}')
    corrected = ('{"action":{"action":"edit_project_settings","operations":'
                 '[{"op":"remove_autoload","name":"ExactName"}]}}')
    return base.replace(old, corrected)


def ask_text(text, args, names):
    """Use public MCP names and keep the librarian body and query intact."""
    names = set(names)
    budget = args.get('budget_chars', 8000)
    if not isinstance(budget, int) or isinstance(budget, bool):
        budget = 8000
    budget = max(400, budget)

    prefix = '[Librarian]: nothing in the project index matches «'
    boundary = '». Try other English terms'
    marker = text.rfind(boundary)
    query = args.get('query')
    if marker >= len(prefix) and text.startswith(prefix) and isinstance(query, str):
        captured = text[len(prefix):marker]
        if captured == query.strip():
            source_tail = text[marker + 2:]
            near_at = source_tail.find(' Similar identifiers that DO exist in the project index:')
            near = source_tail[near_at:] if near_at >= 0 else ''
            suggestions = []
            if 'search' in names:
                suggestions.append('search for literal text')
            if 'tree' in names:
                suggestions.append('tree for project paths')
            if 'ask' in names:
                suggestions.append('ask with other English terms')
            tail = '. Try other English terms (synonyms of function/class/signal/node names)'
            if suggestions:
                tail += ', or ' + ', '.join(suggestions)
            tail += '.' + near
            fixed = len(prefix) + len('»') + len(tail)
            room = budget - fixed
            if room < 0:
                tail = '. No matches in the project index.'
                room = budget - len(prefix) - len('»') - len(tail)
            shown = captured if len(captured) <= room else (captured[:max(0, room - 1)] + '…')
            return prefix + shown + '»' + tail

    footer_start = text.rfind('\nNext: ')
    if footer_start >= 0 and text.endswith('Line numbers are 1-based.'):
        return text[:footer_start + 1] + _footer(names)
    if text.startswith('Next: ') and text.endswith('Line numbers are 1-based.'):
        return _footer(names)
    if len(text) <= budget:
        return text
    return text[:max(0, budget - 1)] + '…'


def _footer(names):
    suggestions = []
    if 'functions' in names:
        suggestions.append('functions for exact code bodies')
    if 'search' in names:
        suggestions.append('search for literal text')
    if 'read' in names:
        suggestions.append('read only paths returned by search or tree')
    if 'tree' in names:
        suggestions.append('tree for project paths')
    if 'ask' in names:
        suggestions.append('ask again with other terms')
    if not suggestions:
        return 'Next: use tools/list to inspect available project tools.'
    return 'Next: ' + '; '.join(suggestions) + '. Line numbers are 1-based.'
