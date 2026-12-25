"""MCP text views over the single authorized result, without project access."""
import json
from itertools import groupby


def _window(rows):
    # Two context windows may overlap. Prefer a focused hit to a context line,
    # and complete text to a clipped prefix. Preserve indentation and blank lines.
    lines = {}
    labels = {}
    cut = False
    for row in rows:
        for hit in (row, *row.get('other_hits', ())):
            labels[hit['line']] = hit.get('function')
        for part in row['snippet'].split('\n'):
            number, sep, _ = part.partition(': ')
            if not sep or not number.isdecimal():
                cut = True  # The snippet limit cut a line label.
                continue
            index = int(number)
            rank = (index == row['line'], not part.endswith('…'), len(part))
            previous = lines.get(index)
            if previous is not None and previous[1] != part:
                # A neighbouring window may supply the missing suffix. Keep the
                # complete line and signal that a contributing snippet was capped.
                cut = True
            if previous is None or rank > previous[0]:
                lines[index] = (rank, part)
    for number in sorted(lines):
        name = labels.get(number)
        yield lines[number][1] + (f'  [{name}]' if name else '')
    if cut:
        yield '…'


def _compact(result):
    parts = []
    for path, rows in groupby(result['matches'], key=lambda row: row['path']):
        parts.append(path + ':')
        parts.extend(_window(rows))
    if not parts:
        parts.append('No matches')
    if 'next_offset' in result:
        parts.append('truncated=%s next_offset=%s' % (json.dumps(result['truncated']),
                                                      json.dumps(result['next_offset'])))
    elif result['truncated']:
        parts.append('truncated=true; use offset=0 to page')
    if 'metrics' in result:
        parts.append('metrics: ' + json.dumps(result['metrics'], separators=(',', ':')))
    return '\n'.join(parts)


def tool_response(name, args, payload, *, modern):
    failed = not payload.get('ok')
    text = None
    if not failed and args.get('format') != 'full' and (modern or 'format' in args):
        result = payload['result']
        if name == 'search':
            text = _compact(result)
        elif name == 'functions' and result.get('functions') and not result['missing']:
            text = '\n\n'.join(item['snippet'] for item in result['functions'])
    reply = {'isError': failed}
    if text is None:
        text = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    elif 'format' not in args:
        reply['structuredContent'] = payload
    reply['content'] = [{'type': 'text', 'text': text}]
    return reply
