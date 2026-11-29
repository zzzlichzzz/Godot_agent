"""Check the shape of a terminal proposal before native JSON recovery or ranking."""
import json
import re


def attached_refs(body, tail):
    """Only complete, named data blocks may follow the JSON fence before DONE."""
    if not tail.startswith('===') or '_ref"' not in body or '```agent_action' in tail: return False
    try: obj=json.loads(body)
    except (ValueError,RecursionError):return False
    if not isinstance(obj,dict):return False
    steps=obj.get('steps') if obj.get('action')=='plan' else obj.get('operations')
    labels={v for step in (steps if isinstance(steps,list) else [obj]) if isinstance(step,dict)
            for k in ('content_ref','search_ref','replace_ref') for v in [step.get(k)]
            if isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}',v)}
    lines=iter(tail.splitlines());seen=set()
    for line in lines:
        if not line.strip():continue
        if line=='===DONE===':return bool(seen) and seen==labels and not any(x.strip() for x in lines)
        m=re.fullmatch(r'===([A-Za-z0-9_-]{1,80})===',line)
        if not m or m[1] not in labels or m[1] in seen:return False
        seen.add(m[1]);end='===END_'+m[1]+'==='
        if not any(row==end for row in lines):return False
    return False


def _named(action):
    if not isinstance(action, dict):
        return False
    name = action.get('action')
    return isinstance(name, str) and bool(name.strip())


def valid_names(action):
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
    return not valid_names(obj)
