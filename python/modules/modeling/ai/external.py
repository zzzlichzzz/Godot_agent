"""Bounded MCP command lease/replay. Caller holds the shared workspace lock."""
from copy import deepcopy
from time import time
from python.kernel.errors import AppError
from .commands import execute,working


def invoke(args,ctx,store,scope):
    links=ctx.port('modeling_links')
    id=scope['connection_id']
    row=links.load(id)
    grant=row['grant'] if row else None
    now=time()
    if (not row or row['status']!='connected' or not links.live(id) or not grant or
        grant['scope']!=scope or grant['status'] not in ('approved','offered') or
        not grant['approved_at']<=now<grant['expires_at']):
        raise AppError('conflict','MCP-согласие отозвано, изменено, закрыто или истекло.')
    idempotency=args['request_id']
    fingerprint=store.digest(args)
    calls=grant['calls']
    previous=calls.get(idempotency)
    if previous:
        if previous['fingerprint']!=fingerprint:
            raise AppError('conflict','MCP request ID уже связан с другим телом.')
        if 'result' in previous:return deepcopy(previous['result'])
        if 'error' in previous:
            error=previous['error']
            raise AppError(error['kind'],error['message'],error.get('hint',''),error.get('details'))
    else:
        if grant['status']!='approved' or len(calls)>=8:
            raise AppError('conflict','Предложение завершено или исчерпан MCP command budget.')
        if len(calls)==7 and args['command'] not in ('draft_offer','draft_reject'):
            raise AppError('unavailable','Остался один вызов: draft_offer или draft_reject.')
        if args['command']!='draft_offer':working(args,ctx,store,scope)
        before=store.digest(row)
        calls[idempotency]=dict(fingerprint=fingerprint)
        links.save(id,before,row)  # durable reservation before a private draft effect
    before=store.digest(row)
    try:
        result=execute(args,ctx,store,scope)
    except AppError as exc:
        calls[idempotency]['error']=exc.payload()
        links.save(id,before,row)
        raise
    calls[idempotency]['result']=deepcopy(result)
    if args['command'] in ('draft_offer','draft_reject'):
        grant['status']='offered' if args['command']=='draft_offer' else 'revoked'
    links.save(id,before,row)
    return result
