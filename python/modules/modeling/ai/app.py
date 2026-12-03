"""Checked draft/completion entrypoint; no JSON can mint its authority."""
from python.kernel.errors import AppError
from .commands import execute
from .external import invoke


def call(tool, args, ctx):
    if tool!='modeling_ai':
        raise AppError('unknown_tool','modeling.ai не владеет этим инструментом.')
    identity=args.get('identity') if isinstance(args,dict) else None
    chat_id=identity.get('chat_id') if isinstance(identity,dict) else None
    scope=ctx.port('modeling_ai_authority').require(chat_id)
    if identity!=scope['context']['identity'] or args['draft_id']!=scope['draft_id']:
        raise AppError('denied','Identity или draft не совпадает с одобренным modeling scope.')
    store=ctx.port('modeling_store')
    with store.locked():
        if scope.get('transport')=='mcp':return invoke(args,ctx,store,scope)
        return execute(args,ctx,store,scope)
