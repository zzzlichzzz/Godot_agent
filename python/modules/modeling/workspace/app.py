"""Manual tool: one authority check, lock and shared core for every client."""
from python.kernel.errors import AppError
from .commands import execute, state
from .publication import publication


def call(tool, args, ctx):
    if tool!='modeling_workspace':
        raise AppError('unknown_tool', 'Неизвестный инструмент моделирования.')
    ctx.port('modeling_manual').require()
    core, store = ctx.port('modeling_core'), ctx.port('modeling_store')
    with store.locked():
        if isinstance(args,dict) and (str(args.get('action','')).startswith('publish_') or args.get('action')=='open'):
            return publication(args,core,store,ctx)
        return execute(args, core, store)
