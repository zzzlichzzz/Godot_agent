"""Fit a function card in one chat read, accounting for JSON string escaping."""
import json


def _size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':')))


def _rows(rows, budget, count):
    kept = []
    for row in rows[:count]:
        size = _size(row) + 1
        if size > budget: break
        kept.append(row); budget -= size
    return kept, len(rows)-len(kept)


def bounded(result):
    card = result['function_context']; body = card['body'][:9000]
    while _size(body)>12000: body = body[:len(body)*3//4]
    members, omitted = _rows(card['members'], 5500, 40)
    places, more = _rows(result['usages'], 9000, 50)
    return dict(result, usages=places, function_context=dict(card, body=body, body_truncated=len(body)<len(card['body']),
                members=members, omitted_members=omitted, omitted_usages=more))
