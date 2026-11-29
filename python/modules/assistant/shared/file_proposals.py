"""File operation fields shared by the public planning contract, judge and chat feedback."""
from python.kernel.schema import validate


TEXT = {'type': 'string', 'minLength': 1, 'maxLength': 200000}
CONTENT = {'type': 'string', 'maxLength': 200000}
PATH = dict(TEXT, description='Путь в проекте, например res://scripts/player.gd.')


def _operation(**fields):
    return {'type': 'object', 'properties': {'path': PATH, **fields},
            'required': ['path', *fields], 'additionalProperties': False}


OPERATIONS = {'type': 'array', 'minItems': 1, 'maxItems': 30, 'items': {
    'type': 'object', 'minProperties': 1, 'maxProperties': 1,
    'properties': {'create_file': _operation(content=CONTENT),
                   'patch_file': _operation(search=dict(TEXT, description='Точный уникальный фрагмент.'),
                                            replace=CONTENT),
                   'move_file': _operation(dest=PATH)},
    'additionalProperties': False,
}}


def file_issue(action, *, native_types_only=False):
    """Check required text fields after native aliases and content references are resolved."""
    if not isinstance(action, dict): return None
    kind = action.get('action'); steps = None
    if kind == 'plan': steps = action.get('steps')
    elif kind == 'transaction': steps = action.get('operations')
    elif kind == 'project_command':
        cmd = action.get('command')
        if isinstance(cmd, dict) and cmd.get('type') == 'atomic_files': steps = cmd.get('operations')
    schemas = OPERATIONS['items']['properties']
    for i, step in enumerate(steps if isinstance(steps, list) else [action], 1):
        op = step.get('action') if isinstance(step, dict) else None
        if not isinstance(op, str) or op not in schemas: continue
        schema = schemas[op]; prefix = (f'Шаг {i}, ' if steps is not None else '') + op
        for key in schema['required']:
            # The legacy judge already returns documented findings for missing
            # fields, content and destinations. Guard the operands it indexes
            # or calls string methods on; keep those existing verdicts intact.
            if native_types_only and (key not in ('path','search') or step.get(key) is None or isinstance(step[key],str)): continue
            if key not in step: return f'{prefix}: отсутствует обязательное поле {key}.'
            if validate(step[key], schema['properties'][key]): return f'{prefix}: проверь текстовое поле {key}.'
