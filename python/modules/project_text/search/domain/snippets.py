"""Keep the first match visible within the line and optional snippet budgets."""
from python.kernel.text import clip_snippet_line, snippet_length_note

from ..settings import SNIPPET_LINE_MAX


def _span(line, haystack, needle):
    start = haystack.index(needle)
    end = start + len(needle)
    if len(haystack) == len(line):
        return start, end
    # Unicode lower() can expand characters (e.g. İ). Slice ORIGINAL text, not folded offsets.
    cursor = 0
    for i, char in enumerate(line):
        following = cursor + len(char.lower())
        if cursor <= start < following:
            left = i
        if following >= end:
            return left, i + 1
        cursor = following


def _focused(line, start, end, room):
    width = end - start
    left = max(0, start - max(0, room - width - 2) // 2)
    lead = '…' if left and width < room else ''
    remaining = room - len(lead)
    chunk = line[left:left+remaining]
    if left + len(chunk) < len(line) and end - left != remaining:
        chunk = chunk[:-1] + '…'
    return lead + chunk


def _default_line(line, haystack, needle):
    if len(line) > SNIPPET_LINE_MAX and needle in haystack:
        start, end = _span(line, haystack, needle)
        if start and end > SNIPPET_LINE_MAX:
            return _focused(line, start, end, SNIPPET_LINE_MAX) + snippet_length_note(line)
    return clip_snippet_line(line, SNIPPET_LINE_MAX)


def snippet(lines, group, query, haystack, needle):
    hit = group[0]
    limit = query.snippet_chars
    low = max(0, hit - query.context_lines)
    high = min(len(lines), group[-1] + query.context_lines + 1)
    if limit is not None:
        start, end = _span(lines[hit], haystack[hit], needle)
        label = f'{hit+1}: '
        before = sum(len(f'{i+1}: {clip_snippet_line(lines[i], SNIPPET_LINE_MAX)}\n') for i in range(low, hit))
        if end > SNIPPET_LINE_MAX or before + len(label) + end >= limit:
            room = min(SNIPPET_LINE_MAX, limit - len(label))
            return label + _focused(lines[hit], start, end, room)
    parts = []
    used = 0
    for number in range(low, high):
        line = lines[number]
        text = (_default_line(line, haystack[number], needle) if limit is None
                else clip_snippet_line(line, SNIPPET_LINE_MAX))
        part = f'{number+1}: {text}'
        if parts:
            part = '\n' + part
        if limit is not None and used + len(part) > limit:
            return (''.join(parts) + part)[:limit - 1] + '…'
        parts.append(part)
        used += len(part)
    return ''.join(parts)
