"""Strict trusted-native envelope; one behavior owner and one project publication funnel."""
from .commands import execute, fail
from .publication import FIELDS, call as publish
from .ai import execute as draw
from .skill import call as skill
from .ai_context import context
from .ai_mcp import FIELDS as MCP_FIELDS, execute as mcp

ALLOWED = dict(list=set(), generators=set(), new={'request_id', 'chat_id', 'name', 'width', 'height'},
    state={'identity'}, read={'identity'}, batch={'identity', 'expected_revision', 'request_id', 'operations'},
    undo={'identity', 'expected_revision', 'request_id'}, redo={'identity', 'expected_revision', 'request_id'},
    close={'identity', 'expected_revision', 'request_id', 'discard'},
    reopen={'identity', 'expected_revision', 'request_id'},
    bind_chat={'identity','expected_revision','request_id','chat_id'}, ai_context={'identity'}, **FIELDS, **MCP_FIELDS)


def call(tool, args, ctx):
    if tool == 'graphics_skill': return skill(args)
    if tool == 'graphics_ai': return draw(args,ctx)
    if tool != 'graphics_workspace': fail('Unknown graphics tool.', 'unknown_tool')
    ctx.port('graphics_manual').require()
    if not isinstance(args, dict) or not isinstance(args.get('action'), str): fail('Graphics action required.')
    action = args['action']
    if action not in ALLOWED or set(args) != ALLOWED[action] | {'action'}: fail('Unknown graphics action fields.')
    store = ctx.port('graphics_store')
    with store.locked():
        if action in MCP_FIELDS: return mcp(args,store,ctx)
        if action=='ai_context':
            from .commands import get
            _,session=get(args,store)
            return context(session.document,session.identity)
        return publish(args, store, ctx) if action in FIELDS else execute(args, store)
