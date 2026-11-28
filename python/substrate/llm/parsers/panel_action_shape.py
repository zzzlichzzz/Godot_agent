"""Check the shape of a terminal proposal before native JSON recovery or ranking."""
import json


def _named(action):
    if not isinstance(action, dict):
        return False
    name = action.get('action')
    return isinstance(name, str) and bool(name.strip())


def _valid_names(action):
    if not _named(action):
        return False
    kind = action['action']
    steps = action.get('steps') if kind == 'plan' else action.get('operations') if kind == 'transaction' else None
    if kind == 'project_command' and isinstance(action.get('command'), dict) and action['command'].get('type') == 'atomic_files':
        steps = action['command'].get('operations')
    return not isinstance(steps, list) or all(_named(step) for step in steps)


def bad_shape(body):
    if not body: return False
    try: obj, end = json.JSONDecoder().raw_decode(body.lstrip())
    except (ValueError, RecursionError): return False  # Native parser handles malformed JSON.
    if body.lstrip()[end:].lstrip().startswith(('{', '[')): return True
    if isinstance(obj, dict) and 'action' not in obj:
        from .parser_base import _unwrap_action_wrapper
        obj = _unwrap_action_wrapper(obj, [])
    return not _valid_names(obj)
