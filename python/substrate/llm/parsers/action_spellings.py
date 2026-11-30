"""Exact protocol spellings. Never rename keys inside user data or guess an operation."""
import json
import re

from .panel_action_shape import attached_refs


SPELLINGS = ('action', 'action_agent', 'agent_action')
JS_LABELS = json.dumps(SPELLINGS)
_FIELD = re.compile(r'"(?:'+'|'.join(SPELLINGS[1:])+r')"\s*:')


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs): raise ValueError('duplicate key')
    return result


def invalid_constant(_):
    raise ValueError('not JSON')


def _rename(obj):
    if not isinstance(obj, dict): return False
    keys = [k for k in SPELLINGS if k in obj]
    if len(keys) > 1: raise ValueError('ambiguous action field')
    if not keys or keys[0] == 'action': return False
    obj['action'] = obj.pop(keys[0])
    return True


def normalize(obj):
    changed = _rename(obj)
    if not isinstance(obj, dict): return changed
    name = obj.get('action')
    steps = obj.get('steps') if name == 'plan' else obj.get('operations') if name == 'transaction' else None
    command = obj.get('command')
    if name == 'project_command' and isinstance(command, dict) and command.get('type') == 'atomic_files':
        steps = command.get('operations')
    if isinstance(steps, list):
        for step in steps: changed |= _rename(step)
    return changed


def _check_recovery_keys(body):
    # Inspect the pinned parser's candidates, never choose an operation here.
    # Its ordinary json.loads would otherwise discard conflicting duplicate keys.
    from .parser_base import _build_candidates
    checked = False
    decoder = json.JSONDecoder(object_pairs_hook=unique, parse_constant=invalid_constant)
    for _, candidate in _build_candidates(body):
        try:
            decoder.raw_decode(candidate.lstrip())
        except json.JSONDecodeError:
            continue
        checked = True
    if not checked:
        raise ValueError('unverifiable malformed action')


def _without_trailing_commas(body):
    """Change JSON punctuation only; preserve strings and any attached body after the root."""
    if not body.lstrip().startswith(('{', '[')): return body
    out = []
    depth = 0
    quoted = escaped = False
    for index, char in enumerate(body):
        if quoted:
            if escaped: escaped = False
            elif char == '\\': escaped = True
            elif char == '"': quoted = False
        elif char == '"': quoted = True
        elif char in '{[': depth += 1
        elif char in '}]':
            depth -= 1
            if depth == 0: return ''.join(out) + body[index:]
        elif char == ',':
            next_index = index + 1
            while next_index < len(body) and body[next_index] in ' \t\r\n': next_index += 1
            if next_index < len(body) and body[next_index] in '}]': continue
        out.append(char)
    return ''.join(out)


def canonical_body(body, *, alias_label=False):
    """Keep native recovery for the original dialect. An alias needs one exact JSON object."""
    needs_alias = alias_label or bool(_FIELD.search(body))
    stripped = body.lstrip()
    decoder = json.JSONDecoder(object_pairs_hook=unique, parse_constant=invalid_constant)
    try:
        obj, end = decoder.raw_decode(stripped)
    except json.JSONDecodeError:
        repaired = _without_trailing_commas(body)
        stripped = repaired.lstrip()
        try:
            obj, end = decoder.raw_decode(stripped)
        except json.JSONDecodeError:
            if needs_alias: raise
            _check_recovery_keys(body)
            return body  # Preserve checked native recovery without losing duplicate-key evidence.
        body = repaired
    if not needs_alias: return body
    rest = stripped[end:]
    changed = normalize(obj)
    if not changed and not alias_label: return body
    if not isinstance(obj, dict) or not isinstance(obj.get('action'), str): raise ValueError('missing action')
    head = json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    if rest.strip() and not attached_refs(head, rest.strip()+'\n===DONE==='):
        raise ValueError('unexpected data after action')
    return head + rest if changed else body
