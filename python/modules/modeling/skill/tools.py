from python.kernel.tool_spec import ToolSpec

TOOLS=(ToolSpec(name='modeling_skill',description='Discover or progressively load the bundled Godot modeling skill; no project context or extra rights. '
    'MCP: load section mcp alone before editing and inspect the result; modeling_workspace is manual-only, not a context reader.',
    args=dict(type='object',additionalProperties=False,required=['command'],properties=dict(
        command=dict(type='string',enum=['discover','load']),
        sections=dict(type='array',minItems=1,maxItems=4,items=dict(type='string',maxLength=32)))),
    result=dict(type='object'),effects='read',idempotent=True,cost='cheap',availability='*',
    errors=('invalid_input','not_found','unavailable'),limits=dict(sections=4,bytes=16000)),)
