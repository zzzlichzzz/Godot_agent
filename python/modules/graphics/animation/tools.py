"""Public contracts for the native animation workspace and scoped artist draft."""
from python.kernel.tool_spec import ToolSpec

WORKSPACE = dict(type='object', additionalProperties=False, required=['action'], properties={
    'action': dict(type='string', enum=['list','new','state','read','batch','undo','redo','close','reopen','bind_chat','ai_context','preview','mcp_list','mcp_prepare','mcp_decision','publish_prepare','publish_list','publish_preview','publish_confirm','publish_rollback']),
    'identity': dict(type='object'), 'request_id': dict(type='string', minLength=1, maxLength=80), 'chat_id': dict(type='string', minLength=1, maxLength=80),
    'name': dict(type='string', minLength=1, maxLength=160), 'width': dict(type='integer', minimum=1, maximum=32), 'height': dict(type='integer', minimum=1, maximum=32),
    'expected_revision': dict(type='integer', minimum=0), 'operations': dict(type='array', minItems=1, maxItems=256, items=dict(type='object')),
    'discard': dict(type='boolean'), 'query': dict(type='object'), 'approved': dict(type='boolean'), 'connection_id': dict(type='string', minLength=32, maxLength=32),
     'ticket_id': dict(type='string', minLength=32, maxLength=64), 'path': dict(type='string', maxLength=240),
     'plan_id': dict(type='string', maxLength=64), 'digest': dict(type='string', maxLength=128),
     'side': dict(type='string', enum=['before', 'after']), 'offset': dict(type='integer', minimum=0),
     'limit': dict(type='integer', minimum=1, maximum=32768)})
AI = dict(type='object', additionalProperties=False, required=['command','identity','draft_id','request_id'], properties={
    'command': dict(type='string', enum=['draft_create','draft_read','draft_batch','draft_preview','draft_diagnostics','draft_offer','draft_reject']),
    'identity': dict(type='object'), 'draft_id': dict(type='string', minLength=1, maxLength=60), 'request_id': dict(type='string', minLength=1, maxLength=64),
    'plan': dict(type='object'), 'expected_revision': dict(type='integer', minimum=0), 'operations': dict(type='array', minItems=1, maxItems=256, items=dict(type='object')),
    'query': dict(type='object'), 'feedback': dict(type='object')})

TOOLS = (ToolSpec(name='graphics_animation', description='Нативная покадровая пиксельная анимация 1..32×32, история, точный preview и MCP consent.',
    args=WORKSPACE, result=dict(type='object'), effects='write', idempotent=True, availability='editor', errors=('invalid_input','not_found','conflict','stale_plan','denied','unavailable'),
    limits=dict(width=32, height=32, frames=16, commands=256)),
    ToolSpec(name='graphics_animation_ai', description='Изолированный AI-черновик анимации: кадры, durations, preview, один offer/Undo или reject; требует отдельного consent.',
    args=AI, result=dict(type='object'), effects='write', idempotent=True, availability='editor', errors=('invalid_input','not_found','conflict','stale_plan','denied','unavailable'),
    limits=dict(commands=32, seconds=300, canvas=32, frames=16)))
