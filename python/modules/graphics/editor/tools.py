"""Native envelope, never a model-authority grant. Exact action fields are checked by app."""
from python.kernel.tool_spec import ToolSpec

ARGS = dict(type='object', additionalProperties=False, required=['action'], properties={
    'action': dict(type='string', enum=['list', 'generators', 'new', 'state', 'read', 'batch', 'undo', 'redo', 'close', 'reopen',
        'open', 'import_png', 'publish_prepare', 'publish_list', 'publish_preview', 'publish_confirm', 'publish_rollback']),
    'identity': dict(type='object'), 'request_id': dict(type='string', minLength=1, maxLength=80),
    'chat_id': dict(type='string', minLength=1, maxLength=80), 'name': dict(type='string', minLength=1, maxLength=160),
    'width': dict(type='integer', minimum=1, maximum=256), 'height': dict(type='integer', minimum=1, maximum=256),
    'expected_revision': dict(type='integer', minimum=0, maximum=9007199254740991),
    'operations': dict(type='array', minItems=1, maxItems=256, items=dict(type='object')),
    'discard': dict(type='boolean'), 'approved': dict(type='boolean'), 'path': dict(type='string', maxLength=240),
    'plan_id': dict(type='string'), 'digest': dict(type='string'), 'side': dict(type='string', enum=['before', 'after']),
    'offset': dict(type='integer', minimum=0), 'limit': dict(type='integer', minimum=1, maximum=32768)})

TOOLS = (ToolSpec(name='graphics_workspace', description='Ручной режим «Графика»: пиксельные документы, слои, '
    'история и сохранённые параметры генераторов. Требует изолированного доверенного native UI scope; '
    'не даёт модели разрешения рисовать или записывать файлы проекта.', args=ARGS,
    result=dict(type='object'), effects='write', idempotent=True,
    errors=('invalid_input', 'not_found', 'conflict', 'stale_plan', 'denied', 'unavailable'),
    availability='editor', limits=dict(width=256, height=256, layers=16, sessions=8, operations=256)),)
