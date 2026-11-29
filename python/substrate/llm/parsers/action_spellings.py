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


def canonical_body(body, *, alias_label=False):
    """Keep native recovery for the original dialect. An alias needs one exact JSON object."""
    if not alias_label and not _FIELD.search(body): return body
    stripped = body.lstrip()
    obj, end = json.JSONDecoder(object_pairs_hook=unique, parse_constant=invalid_constant).raw_decode(stripped)
    rest = stripped[end:]
    changed = normalize(obj)
    if not changed and not alias_label: return body
    if not isinstance(obj, dict) or not isinstance(obj.get('action'), str): raise ValueError('missing action')
    head = json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    if rest.strip() and not attached_refs(head, rest.strip()+'\n===DONE==='):
        raise ValueError('unexpected data after action')
    return head + rest if changed else body
