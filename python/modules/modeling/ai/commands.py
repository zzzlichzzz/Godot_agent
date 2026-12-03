"""Checked draft transitions, scoped feedback and durable request replay."""
from time import time
from python.kernel.errors import AppError


def fail(message, kind='invalid_input'):
    raise AppError(kind,message)


def result(core,payload,draft_id):
    draft=core.restore(payload['checkpoint'])
    return dict(draft_id=draft_id,revision=draft.document['revision'],
        base_revision=payload['base_revision'],base_digest=payload['base_digest'],
        summary=core.read(draft.document),state='DRAFT')


def diagnose(core,document,ids):
    report=core.diagnose(document)
    issues=[row for row in report['issues'] if row['element_id'] in ids]
    return dict(report,issues=issues,omitted_issues=len(report['issues'])-len(issues))


def working(args,ctx,store,scope):
    core,drafts=ctx.port('modeling_core'),ctx.port('modeling_drafts')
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
    if args['command']=='draft_offer':
        return ctx.port('modeling_completion')(args,ctx,scope)
    core,drafts,session=working(args,ctx,store,scope)
    identity,command,draft_id=args['identity'],args['command'],args['draft_id']
    payload=drafts.load(draft_id)
    if command=='draft_create':
        if set(args)!={'command','identity','draft_id','request_id','expected_revision'}:
            fail('draft_create требует identity, draft/request ID и expected_revision.')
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
        ctx.port('modeling_ai_authority').require(identity['chat_id'])
        drafts.save(draft_id,None,payload)
        return result(core,payload,draft_id)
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
        if not isinstance(query,dict) or set(query)-{'ids','fields','offset','limit'}:
            fail('Draft read принимает только IDs, fields и pagination.')
        fields=query.get('fields',scope['context']['fields'])
        selected=query.get('ids',ids)
        if (not isinstance(fields,list) or any(f not in scope['context']['fields'] for f in fields)
                or not isinstance(selected,list) or any(not isinstance(id,str) or id not in ids for id in selected)):
            fail('Чтение выходит за одобренные IDs/fields.','denied')
        return core.read(draft.document,'elements',**dict(query,ids=selected,fields=fields))
    if command=='draft_diagnostics':
        return dict(result(core,payload,draft_id),diagnostics=diagnose(core,draft.document,ids))
    if command=='draft_reject':
        drafts.save(draft_id,store.digest(payload),dict(payload,status='rejected',updated_at=time()))
        return dict(draft_id=draft_id,state='REJECTED')
    if command!='draft_batch':
        fail('Неизвестная draft-команда.')
    receipt=draft.transact(draft.identity,args['expected_revision'],args['request_id'],args['operations'])
    core.check_scope(base,draft.document,scope['context']['ids'])
    ids=sorted(set(ids)|({e['id'] for e in draft.document['elements']}-{e['id'] for e in base['elements']}))
    updated=dict(payload,checkpoint=core.checkpoint(draft),updated_at=time())
    ctx.port('modeling_ai_authority').require(identity['chat_id'])
    drafts.save(draft_id,store.digest(payload),updated)
    return dict(result(core,updated,draft_id),receipt=receipt,diagnostics=diagnose(core,draft.document,ids))
