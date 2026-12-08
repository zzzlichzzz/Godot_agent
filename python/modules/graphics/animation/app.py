"""One native envelope for animation timeline/playback and its scoped AI."""
from .commands import execute, fail
from .context import context
from .mcp import FIELDS as MCP_FIELDS, execute as mcp
from .ai import execute as ai
from .preview import preview
from .publication import FIELDS as PUBLICATION_FIELDS, call as publish

ALLOWED = dict(list=set(), new={'request_id', 'chat_id', 'name', 'width', 'height'},
    state={'identity'}, read={'identity'}, batch={'identity', 'expected_revision', 'request_id', 'operations'},
    undo={'identity', 'expected_revision', 'request_id'}, redo={'identity', 'expected_revision', 'request_id'},
    close={'identity', 'expected_revision', 'request_id', 'discard'}, reopen={'identity', 'expected_revision', 'request_id'},
    bind_chat={'identity', 'expected_revision', 'request_id', 'chat_id'}, ai_context={'identity'},
    preview={'identity', 'query'}, **MCP_FIELDS, **PUBLICATION_FIELDS)


def call(tool, args, ctx):
    if tool == 'graphics_animation_ai': return ai(args, ctx)
    if tool != 'graphics_animation': fail('Unknown animation tool.', 'unknown_tool')
    ctx.port('animation_manual').require()
    if not isinstance(args, dict) or not isinstance(args.get('action'), str): fail('Animation action required')
    action = args['action']
    if action not in ALLOWED or set(args) != ALLOWED[action] | {'action'}: fail('Unknown animation action fields')
    store = ctx.port('animation_store')
    with store.locked():
        if action in MCP_FIELDS: return mcp(args, store, ctx)
        if action == 'ai_context':
            from .commands import get
            _, session = get(args, store); return context(session.document, session.identity)
        if action == 'preview':
            from .commands import get
            _, session = get(args, store); result, _ = preview(session.document, args['query']); return result
        if action in PUBLICATION_FIELDS: return publish(args, store, ctx)
        return execute(args, store)
