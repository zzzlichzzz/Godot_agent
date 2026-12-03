"""Manual tool: one authority check, lock and shared core for every client."""
from python.kernel.errors import AppError
from .commands import execute, state


def call(tool, args, ctx):
    if tool!='modeling_workspace':
        raise AppError('unknown_tool', 'Неизвестный инструмент моделирования.')
    ctx.port('modeling_manual').require()
    core, store = ctx.port('modeling_core'), ctx.port('modeling_store')
    with store.locked():
        return execute(args, core, store)
