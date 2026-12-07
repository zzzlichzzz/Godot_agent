"""Stable native workspace envelope; operation rules belong to modeling_core."""
from python.kernel.tool_spec import ToolSpec

ARGS = dict(type='object', additionalProperties=False, required=['action'], properties={
    'action':dict(type='string', enum=['list','new','state','read','meshes','batch','undo','redo','close','reopen',
        'open','publish_prepare','publish_groups','publish_list','publish_preview','publish_confirm','publish_rollback',
        'draft_accept','draft_reject','draft_list','draft_state','draft_read','draft_meshes','ai_context','bind_chat',
        'mcp_list','mcp_prepare','mcp_decision','safety_report','safety_repair_prepare']),
    'identity':dict(type='object'), 'request_id':dict(type='string', maxLength=64),
    'expected_revision':dict(type='integer', minimum=0), 'name':dict(type='string', maxLength=256),
    'chat_id':dict(type='string', maxLength=64), 'operations':dict(type='array', minItems=1,maxItems=256,items=dict(type='object')),
    'query':dict(type='object'), 'ids':dict(type='array', maxItems=100,items=dict(type='string',maxLength=64)),
    'discard':dict(type='boolean'), 'path':dict(type='string',maxLength=240),
    'merge_groups':dict(type='array',maxItems=100,uniqueItems=True,items=dict(type='string',minLength=1,maxLength=64)),
    'plan_id':dict(type='string',maxLength=64), 'digest':dict(type='string',maxLength=64),
    'approved':dict(type='boolean'), 'side':dict(type='string',enum=['before','after']),
    'include_glb':dict(type='boolean'),
    'include_preview':dict(type='boolean'),
    'continue_previous':dict(type='boolean'),
    'draft_id':dict(type='string',maxLength=64),
    'selected_id':dict(type='string',minLength=1,maxLength=64),
    'reference_id':dict(type='string',minLength=1,maxLength=64),
    'finding_index':dict(type='integer',minimum=0),
    'safety_request':dict(type='object',additionalProperties=False,properties={
        'profile':dict(type='string',minLength=1,maxLength=128),
        'motions':dict(type='array',maxItems=64), 'budgets':dict(type='object')}),
    'connection_id':dict(type='string',minLength=32,maxLength=32),
    'ticket_id':dict(type='string',minLength=32,maxLength=32),
    'fields':dict(type='array',minItems=1,maxItems=14,items=dict(type='string',maxLength=32)),
    'offset':dict(type='integer',minimum=0), 'limit':dict(type='integer',minimum=1,maximum=32768)})

TOOLS = (ToolSpec(name='modeling_workspace',
    description='Ручная вкладка моделирования: рабочие сессии, история, адресное отображение. '
                'Требует доверенного native UI scope; не вызывается моделью. Сохранение source+scene '
                'и необязательного самодостаточного GLB проходит полный preview, отдельное подтверждение '
                'и общую файловую воронку. include_preview добавляет фиксированную сцену просмотра '
                'model_previews/<model_id>/preview.tscn без построения кода моделью.',
    args=ARGS, result=dict(type='object'), effects='write', idempotent=True,
    errors=('invalid_input','not_found','conflict','stale_plan','denied','unavailable'),
    availability='editor', limits=dict(elements=1000, operations=256, sessions=8, page=100)),)
