"""Checked draft transitions, scoped feedback and durable request replay."""
from copy import deepcopy
from time import time
from python.kernel.errors import AppError
from .asset_intent import check_offer, validate as validate_asset_intent


def fail(message, kind='invalid_input'):
    raise AppError(kind,message)


def result(core,payload,draft_id,draft=None,summary=None):
    if draft is None:
        draft=core.restore(payload['checkpoint'])
    if summary is None:
        summary=core.read(draft.document)
    else:
        summary=deepcopy(summary)
    value=dict(draft_id=draft_id,revision=draft.document['revision'],
        base_revision=payload['base_revision'],base_digest=payload['base_digest'],
        summary=summary,state='DRAFT')
    if 'asset_intent' in payload:
        value['asset_intent']=payload['asset_intent']
    return value


def diagnose(core,document,ids,fields):
    return core.diagnostic_feedback(core.diagnose(document),ids,fields,document)


def working(args,ctx,store,scope):
    core=ctx.port('modeling_sessions').compose(ctx.port('modeling_core'))
    drafts=ctx.port('modeling_drafts')
    identity,command,draft_id=args['identity'],args['command'],args['draft_id']
    record=store.load(identity['model_id'])
    if record is None:
        fail('Рабочая modeling-сессия не найдена.','not_found')
    session=core.restore(record['session'])
    if session.identity!=identity or session.closed or identity['project_id']!=store.project_id:
        fail('Рабочая сессия закрыта или принадлежит другому проекту/чату.','conflict')
    current=core.context(session.document,scope['context']['ids'],scope['context']['fields'])
    if current!= {key:value for key,value in scope['context'].items() if key!='identity'}:
        fail('Рабочая ревизия или одобренный контекст изменились.','stale_plan')
    return core,drafts,session


def execute(args,ctx,store,scope):
    command=args['command']
    if command in ('draft_offer','draft_reject') and set(args)!= {
            'command','identity','draft_id','request_id'}:
        fail(f'{command} не принимает дополнительные поля.')
    if args['command']=='draft_offer':
        core,drafts,_=working(args,ctx,store,scope)
        payload=drafts.load(args['draft_id'])
        if payload is not None:
            if payload.get('owner')!=args['identity'] or payload.get('status')!='open':
                fail('Draft не найден или уже закрыт.','not_found')
            if payload.get('scope')!=scope:
                fail('Draft связан с другим разрешённым контекстом.','denied')
        if payload is not None and 'asset_intent' in payload:
            draft=core.restore(payload['checkpoint'])
            check_offer(validate_asset_intent(payload['asset_intent']),draft.document,
                        core.read(draft.document),
                        payload['checkpoint']['base_document'])
        return ctx.port('modeling_completion')(args,ctx,scope)
    core,drafts,session=working(args,ctx,store,scope)
    identity,draft_id=args['identity'],args['draft_id']
    payload=drafts.load(draft_id)
    if command=='draft_create':
        if set(args)-{'command','identity','draft_id','request_id','expected_revision','asset_intent'} or not {
                'command','identity','draft_id','request_id','expected_revision'}<=set(args):
            fail('draft_create требует identity, draft/request ID и expected_revision.')
        intent=validate_asset_intent(args['asset_intent']) if 'asset_intent' in args else None
        if payload is not None:
            if payload.get('create')!=args or payload.get('scope')!=scope:
                fail('Draft ID уже связан с другим запросом.','conflict')
            return result(core,payload,draft_id)
        if args['expected_revision']!=session.document['revision']:
            fail('Рабочая ревизия устарела.','stale_plan')
        drafts.prune_completed()
        active=[p for id in drafts.ids() if (p:=drafts.load(id)) and p.get('status')=='open'
                and p.get('owner')==identity]
        if len(active)>=2:
            fail('Лимит: два активных AI-черновика на сессию.','unavailable')
        draft=session.fork(identity,draft_id)
        payload=dict(status='open',owner=identity,created_at=time(),scope=scope,create=args,
            base_revision=session.document['revision'],base_digest=draft.base_digest,
            checkpoint=core.checkpoint(draft))
        if intent is not None:
            payload['asset_intent']=intent
        ctx.port('modeling_ai_authority').require(identity['chat_id'])
        drafts.save(draft_id,None,payload)
        return result(core,payload,draft_id,draft)
    if payload is None or payload.get('owner')!=identity or payload.get('status')!='open':
        fail('Draft не найден или уже закрыт.','not_found')
    if payload.get('scope')!=scope:
        fail('Draft связан с другим разрешённым контекстом.','denied')
    if payload.get('completion_request') is not None:
        fail('Draft завершает применение; допустим только повтор исходного draft_offer.','conflict')
    draft=core.restore(payload['checkpoint'])
    if draft.identity.get('draft_id')!=draft_id:
        fail('Повреждена identity draft.','conflict')
    allowed={'command','identity','draft_id','request_id'}
    if command=='draft_batch': allowed|={'expected_revision','operations'}
    if command=='draft_read': allowed|={'query'}
    if set(args)!=allowed:
        fail('Неверные поля draft-команды.')
    base=payload['checkpoint']['base_document']
    ids=sorted(set(scope['context']['ids'])|({e['id'] for e in draft.document['elements']}-
                                              {e['id'] for e in base['elements']}))
    if command=='draft_read':
        query=args['query']
        if not isinstance(query,dict) or set(query)-{'view','ids','fields','component','offset','limit'}:
            fail('Draft read принимает только адресованные элементы, анимации или topology pages.')
        selected=query.get('ids',ids)
        if not isinstance(selected,list) or any(not isinstance(id,str) or id not in ids for id in selected):
            fail('Чтение выходит за одобренные IDs/fields.','denied')
        view=query.get('view')
        if view == 'topology':
            if set(query)-{'view','ids','component','offset','limit'}:
                fail('Topology чтение не принимает fields или subtree.')
            if ('geometry' not in scope['context']['fields'] or 'ids' not in query
                    or not 1<=len(selected)<=100 or query.get('component') not in ('vertices','faces','corners')):
                fail('Topology чтение требует одобренный geometry scope, mesh IDs и компонент.')
            return core.read(draft.document,'topology',ids=selected,component=query['component'],
                             offset=query.get('offset',0),limit=query.get('limit',100))
        if view == 'animations':
            if (set(query)-{'view','ids','offset','limit'} or 'ids' not in query or
                    'animations' not in scope['context']['fields'] or not 1<=len(selected)<=100):
                fail('Animation read требует одобренное animations field и явный bounded ID scope.')
            return core.read(draft.document,'animations',ids=selected,offset=query.get('offset',0),
                             limit=query.get('limit',100))
        if view not in (None,'elements') or 'component' in query:
            fail('Draft read не поддерживает этот view.')
        fields=query.get('fields',[field for field in scope['context']['fields'] if field!='animations'])
        if (not isinstance(fields,list) or any(not isinstance(f,str) or f not in scope['context']['fields'] for f in fields)
                or 'animations' in fields or len(set(fields))!=len(fields)):
            fail('Чтение выходит за одобренные IDs/fields.','denied')
        read_query=dict(query,ids=selected,fields=fields)
        read_query.pop('view',None)
        return core.read(draft.document,'elements',**read_query)
    if command=='draft_diagnostics':
        return dict(result(core,payload,draft_id,draft),diagnostics=diagnose(
            core,draft.document,ids,scope['context']['fields']))
    if command=='draft_reject':
        drafts.save(draft_id,store.digest(payload),dict(payload,status='rejected',updated_at=time()))
        return dict(draft_id=draft_id,state='REJECTED')
    if command!='draft_batch':
        fail('Неизвестная draft-команда.')
    receipt=draft.transact(draft.identity,args['expected_revision'],args['request_id'],args['operations'])
    core.check_scope(base,draft.document,scope['context']['ids'],scope['context']['fields'])
    ids=sorted(set(ids)|({e['id'] for e in draft.document['elements']}-{e['id'] for e in base['elements']}))
    updated=dict(payload,checkpoint=core.checkpoint(draft),updated_at=time())
    ctx.port('modeling_ai_authority').require(identity['chat_id'])
    drafts.save(draft_id,store.digest(payload),updated)
    summary=receipt['stats'] if receipt['revision']==draft.document['revision'] else None
    return dict(result(core,updated,draft_id,draft,summary),receipt=receipt,diagnostics=diagnose(
        core,draft.document,ids,scope['context']['fields']))
