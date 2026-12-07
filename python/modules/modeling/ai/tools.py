from python.kernel.tool_spec import ToolSpec
from .asset_intent import ASSET_INTENT_SCHEMA

ARGS = {'type':'object', 'additionalProperties':False, 'required':[
    'command','identity','draft_id','request_id'], 'properties': {
    'command': {'type':'string', 'enum':['draft_create','draft_batch','draft_read',
                                         'draft_diagnostics','draft_reject','draft_offer']},
    'identity': {'type':'object', 'additionalProperties':False, 'required':[
        'project_id','chat_id','session_id','model_id'], 'properties': {
        key:{'type':'string','minLength':1,'maxLength':64} for key in
        ('project_id','chat_id','session_id','model_id')}},
    'draft_id': {'type':'string','minLength':1,'maxLength':64},
    'request_id': {'type':'string','minLength':1,'maxLength':64},
    'expected_revision': {'type':'integer','minimum':0},
    'asset_intent': ASSET_INTENT_SCHEMA,
    'operations': {'type':'array','minItems':1,'maxItems':256,'items':{'type':'object'}},
    'query': {'type':'object'},
}}

TOOLS = (ToolSpec(name='modeling_ai',
    description='Изолированные modeling-попытки в одобренном panel/MCP scope; '
                'готовый draft_offer автоматически применяет результат к рабочей модели одним Undo. Файлы не меняет.',
    args=ARGS, result={'type':'object'}, effects='write', idempotent=True,
    requires_preview=False, availability='editor', cost='bounded',
    errors=('invalid_input','not_found','conflict','stale_plan','denied','unavailable'),
    limits={'rounds':8,'operations':256,'drafts_per_session':2}),)
