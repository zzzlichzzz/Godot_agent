"""Check model reads against the enabled tool, before offering the canonical ticket."""
from python.kernel.errors import AppError
from python.kernel.schema import validate
from .read_actions import READ_ACTIONS, read_requests, unwrap_read


def _integer(value):
    # No rounding, units, exponent, signs or guessing. Bounds are still enforced by the tool.
    if isinstance(value,str) and 0<len(value)<=10 and value.isascii() and value.isdecimal():
        return int(value)
    return value


def checked_read(registry, action):
    action=unwrap_read(action)
    name=action.get('action')
    if not isinstance(name,str) or name not in READ_ACTIONS:raise AppError('invalid_input','Неизвестное чтение.')
    tool,*fields=READ_ACTIONS[name]
    entry=registry.get(tool)
    if not entry or entry.spec.effects!='read':raise AppError('denied','Чтение недоступно: '+name)
    props=entry.spec.args.get('properties',{})
    action=dict(action)
    for field in fields:
        if field in action and props.get(field,{}).get('type')=='integer':action[field]=_integer(action[field])
    ranges=action.get('ranges')
    if name=='read_file' and isinstance(ranges,list) and len(ranges)<=5:
        action['ranges']=[[_integer(n) for n in pair] if isinstance(pair,list) and len(pair)==2 else pair for pair in ranges]
    for tool,args in read_requests(action,30000):
        entry=registry.get(tool)
        if not entry or entry.spec.effects!='read':raise AppError('denied','Чтение недоступно: '+name)
        schema=entry.spec.args
        for key in schema.get('required',()):
            if key not in args:raise AppError('invalid_input',f'{name}: нужно поле {key}.')
        for key,field in schema.get('properties',{}).items():
            if key in args and validate(args[key],field):
                expected=field.get('type','значение по схеме')
                bounds=''.join(f' {op} {field[k]}' for k,op in [('minimum','≥'),('maximum','≤')] if k in field)
                raise AppError('invalid_input',f'{name}: поле {key} — {expected}{bounds}.')
        if validate(args,schema):raise AppError('invalid_input','Проверь поля действия '+name+'.')
    return action


def valid_read_proposal(registry, action):
    """Check a judge candidate without reading the project."""
    try:
        action = unwrap_read(action)
        if action.get('action') == 'lint_scene' and not ('path' in action or 'scene' in action):
            # The turn binds the captured editor scene before offering the read.
            action = dict(action, path='res://active.tscn')
        checked_read(registry, action)
    except AppError:
        return False
    return True
