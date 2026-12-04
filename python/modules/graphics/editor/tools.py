"""Native envelope, never a model-authority grant. Exact action fields are checked by app."""
from python.kernel.tool_spec import ToolSpec

ARGS = dict(type='object', additionalProperties=False, required=['action'], properties={
    'action': dict(type='string', enum=['list', 'generators', 'new', 'state', 'read', 'batch', 'undo', 'redo', 'close', 'reopen',
        'open', 'import_png', 'publish_prepare', 'publish_list', 'publish_preview', 'publish_confirm', 'publish_rollback',
        'ai_context','mcp_list','mcp_prepare','mcp_decision','bind_chat']),
    'identity': dict(type='object'), 'request_id': dict(type='string', minLength=1, maxLength=80),
    'chat_id': dict(type='string', minLength=1, maxLength=80), 'name': dict(type='string', minLength=1, maxLength=160),
    'width': dict(type='integer', minimum=1, maximum=256), 'height': dict(type='integer', minimum=1, maximum=256),
    'expected_revision': dict(type='integer', minimum=0, maximum=9007199254740991),
    'operations': dict(type='array', minItems=1, maxItems=256, items=dict(type='object')),
    'discard': dict(type='boolean'), 'approved': dict(type='boolean'), 'path': dict(type='string', maxLength=240),
    'plan_id': dict(type='string'), 'digest': dict(type='string'), 'side': dict(type='string', enum=['before', 'after']),
    'offset': dict(type='integer', minimum=0), 'limit': dict(type='integer', minimum=1, maximum=32768),
    'connection_id':dict(type='string',minLength=32,maxLength=32),'ticket_id':dict(type='string',maxLength=64)})

TOOLS = (ToolSpec(name='graphics_workspace', description='Ручной режим «Графика»: пиксельные документы, слои, '
    'история и сохранённые параметры генераторов. Требует изолированного доверенного native UI scope; '
    'не даёт модели разрешения рисовать или записывать файлы проекта.', args=ARGS,
    result=dict(type='object'), effects='write', idempotent=True,
    errors=('invalid_input', 'not_found', 'conflict', 'stale_plan', 'denied', 'unavailable'),
    availability='editor', limits=dict(width=256, height=256, layers=16, sessions=8, operations=256)),)

AI_ARGS = dict(type='object', additionalProperties=False, required=['command','identity','draft_id','request_id'], properties={
    'command': dict(type='string', enum=['draft_create','draft_read','draft_diagnostics','draft_preview','draft_batch',
                                       'draft_advance','draft_back','draft_offer','draft_reject']),
    'identity': dict(type='object'), 'draft_id': dict(type='string',minLength=1,maxLength=60),
    'request_id': dict(type='string',minLength=1,maxLength=64), 'expected_revision': dict(type='integer',minimum=0),
    'plan': dict(type='object'), 'operations': dict(type='array',minItems=1,maxItems=128,items=dict(type='object')),
    'query': dict(type='object')})
TOOLS += (
    ToolSpec(name='graphics_skill',description='Discover/load staged pixel drawing skill. Read-only guidance, no permission grant.',
        args=dict(type='object',additionalProperties=False,required=['command'],properties={
            'command':dict(type='string',enum=['discover','load']), 'section':dict(type='string',enum=['workflow','tools','review'])}),
        result=dict(type='object'),effects='read',idempotent=True,availability='editor',errors=('invalid_input',)),
    ToolSpec(name='graphics_ai',description='Scoped staged drawing: silhouette, named regions/ramps, shadows/light, preview and one-Undo offer. '
        'Requires approved native pixel context. No project-file writes.',args=AI_ARGS,result=dict(type='object'),
        effects='write',requires_preview=False,idempotent=True,availability='editor',cost='bounded',
        errors=('invalid_input','not_found','conflict','stale_plan','denied','unavailable'),limits=dict(commands=32,seconds=300,canvas=64)))
