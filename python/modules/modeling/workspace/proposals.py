"""Manual context inspection and durable, retry-safe proposal decisions."""
from python.kernel.errors import AppError
from time import time
from .commands import get, state, opaque
from .safety import accepted, validate_draft


def context(args, core, store):
    if set(args)!={'action','identity','expected_revision','ids','fields'}:
        raise AppError('invalid_input', 'Context требует identity, revision, IDs и fields.')
    _, session = get(args, core, store)
    if args['expected_revision'] != session.document['revision']:
        raise AppError('stale_plan', 'Ревизия контекста изменилась; обновите вид.')
    return dict(identity=session.identity, **core.context(session.document,args['ids'],args['fields']))


def bind_chat(args,core,store):
    if set(args)!={'action','identity','expected_revision','request_id','chat_id'}:
        raise AppError('invalid_input','Chat binding требует полную identity, revision, request и chat ID.')
    chat,request=opaque(args['chat_id']),opaque(args['request_id'])
    model=opaque(args['identity'].get('model_id'))
    old=store.load(model)
    if old and old.get('chat_binding')==args:
        return state(core,old,core.restore(old['session']))
    before,session=get(args,core,store)
    if session.document['revision']!=args['expected_revision']:
        raise AppError('stale_plan','Рабочая модель изменилась перед привязкой чата.')
    data=core.checkpoint(session);data['identity']['chat_id']=chat
    rebound=core.reopen(data,'session_'+store.digest(args)[:32])
    after=dict(before,session=core.checkpoint(rebound),chat_binding=args)
    if chat!=session.identity['chat_id']:
        after['publications']=[]
    store.save(model,store.digest(before),after)
    return state(core,after,rebound)


def inspect(args,core,store,ctx):
    action=args['action'];before,session=get(args,core,store)
    drafts=ctx.port('modeling_drafts')
    base={'action','identity'}
    if action=='draft_list':
        if set(args)!=base|{'offset','limit'}:raise AppError('invalid_input','draft_list требует identity и pagination.')
        offset,limit=args['offset'],args['limit']
        if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=100:
            raise AppError('invalid_input','Некорректная draft pagination.')
        rows=[]
        for id in drafts.ids():
            payload=drafts.load(id)
            if payload and payload.get('owner')==session.identity:
                draft=core.restore(payload['checkpoint'])
                rows.append(dict(draft_id=id,status=payload['status'],summary=core.read(draft.document),
                                 base_revision=payload['base_revision']))
        return dict(items=rows[offset:offset+limit],total=len(rows),
                    next_offset=offset+limit if offset+limit<len(rows) else None)
    allowed=base|{'draft_id'}
    if action=='draft_read':allowed|={'query'}
    if action=='draft_meshes':allowed|={'ids'}
    if set(args)!=allowed:raise AppError('invalid_input','Некорректные поля draft preview.')
    payload=drafts.load(opaque(args['draft_id']))
    if not payload or payload.get('owner')!=session.identity:
        raise AppError('not_found','Нет draft в этой modeling-сессии.')
    draft=(validate_draft(payload,core,store) if payload.get('origin')=='safety_repair'
           else core.restore(payload['checkpoint']))
    if action=='draft_read':return core.read(draft.document,**args['query'])
    if action=='draft_meshes':return core.meshes(draft.document,args['ids'])
    if action!='draft_state':raise AppError('invalid_input','Неизвестный preview action.')
    result=dict(draft_id=args['draft_id'],status=payload['status'],summary=core.read(draft.document),
        base_revision=payload['base_revision'],stale=payload['checkpoint']['base_document']!=session.document,
        diagnostics=core.diagnose(draft.document))
    if payload.get('origin')=='safety_repair':result.update(origin='safety_repair',safety=payload['safety'])
    return result


def decision(args, core, store, ctx):
    if set(args)!={'action','identity','expected_revision','request_id','draft_id'}:
        raise AppError('invalid_input','Draft decision содержит неверные поля.')
    before, session = get(args, core, store)
    identity, draft_id = session.identity, args['draft_id']
    drafts = ctx.port('modeling_drafts')
    payload = drafts.load(draft_id)
    if payload is None or payload.get('owner') != identity:
        raise AppError('not_found','Draft не найден в этой modeling-сессии.')
    command = args['action']
    if payload['status']!='open':
        if payload.get('decision')!=[command,args['expected_revision'],args['request_id']]:
            raise AppError('conflict','Решение по этому draft уже завершено.')
        return payload['decision_result']
    if command=='draft_reject':
        result = dict(state='REJECTED',draft_id=draft_id)
    else:
        draft = (validate_draft(payload,core,store) if payload.get('origin')=='safety_repair'
                 else core.restore(payload['checkpoint']))
        receipt = session.accept(identity,args['expected_revision'],args['request_id'],draft)
        safety = accepted(payload,core,session.document,store,ctx) if payload.get('origin')=='safety_repair' else {}
        checkpoint=core.checkpoint(session)
        after = dict(before,session=checkpoint,dirty=True)
        # Checkpoints cross JSON: receipt pairs may be tuples before persistence, lists after.
        if store.digest(checkpoint)!=store.digest(before['session']):
            store.save(identity['model_id'],store.digest(before),after)
        result = dict(state='ACCEPTED',draft_id=draft_id,revision=receipt['revision'],receipt=receipt,**safety)
    updated = dict(payload,status=result['state'].lower(),updated_at=time(),
        decision=[command,args['expected_revision'],args['request_id']],decision_result=result)
    drafts.save(draft_id,store.digest(payload),updated)
    return result
