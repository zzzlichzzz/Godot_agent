"""Manual tool: one authority check, lock and shared core for every client."""
from python.kernel.errors import AppError
from .commands import execute
from .publication import publication
from .proposals import context, decision, bind_chat, inspect
from .external import execute as external
from .safety import execute as safety


def call(tool, args, ctx):
    if tool!='modeling_workspace':
        raise AppError('unknown_tool', 'Неизвестный инструмент моделирования.')
    ctx.port('modeling_manual').require()
    core = ctx.port('modeling_sessions').compose(ctx.port('modeling_core'))
    store = ctx.port('modeling_store')
    with store.locked():
        if args.get('action') in ('safety_report','safety_repair_prepare'):
            return safety(args,core,store,ctx)
        if args.get('action') in ('mcp_list','mcp_prepare','mcp_decision'):
            return external(args,core,store,ctx)
        if args.get('action')=='bind_chat':return bind_chat(args,core,store)
        if args.get('action') in ('draft_list','draft_state','draft_read','draft_meshes'):
            return inspect(args,core,store,ctx)
        if isinstance(args, dict) and args.get('action') in ('draft_accept','draft_reject'):
            return decision(args, core, store, ctx)
        if isinstance(args, dict) and args.get('action')=='ai_context':
            return context(args, core, store)
        if isinstance(args,dict) and (str(args.get('action','')).startswith('publish_') or args.get('action')=='open'):
            return publication(args,core,store,ctx)
        return execute(args, core, store)
