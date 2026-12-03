"""One common, authority-scoped completion path; never file publication."""
from copy import deepcopy
from python.kernel.errors import AppError
from .commands import get, opaque
from .proposals import decision


def complete(args, ctx, scope):
    """Called under the shared workspace lock by the checked AI application."""
    if set(args)!={'command','identity','draft_id','request_id'} or args['command']!='draft_offer':
        raise AppError('invalid_input','Завершение draft требует identity, draft/request ID.')
    identity,draft_id=args['identity'],args['draft_id']
    opaque(draft_id);opaque(args['request_id'])
    authority=ctx.port('modeling_ai_authority')
    if (authority.require(identity.get('chat_id'))!=scope or identity!=scope['context']['identity']
            or draft_id!=scope['draft_id']):
        raise AppError('denied','Завершение не совпадает с одобренным modeling scope.')
    core,store,drafts=ctx.port('modeling_core'),ctx.port('modeling_store'),ctx.port('modeling_drafts')
    _,session=get(dict(identity=identity),core,store)
    payload=drafts.load(draft_id)
    if not payload or payload.get('owner')!=identity or payload.get('scope')!=scope:
        raise AppError('denied','Нет draft в этом одобренном modeling scope.')
    reserved=payload.get('completion_request')
    if reserved is not None and reserved!=args:
        raise AppError('conflict','Завершение draft уже связано с другим запросом.')
    if reserved is None:
        if payload['status']!='open':
            raise AppError('conflict','Draft уже закрыт.')
        current=dict(core.context(session.document,scope['context']['ids'],
                                  scope['context']['fields']),identity=identity)
        if current!=scope['context']:
            raise AppError('stale_plan','Рабочая модель изменилась; draft не применяется.')
    draft=core.restore(payload['checkpoint'])
    if draft.identity!=dict(identity,draft_id=draft_id):
        raise AppError('conflict','Повреждена identity draft.')
    base=payload['checkpoint']['base_document']
    core.check_scope(base,draft.document,scope['context']['ids'])
    if reserved is None:
        updated=dict(payload,completion_request=deepcopy(args))
        authority.require(identity['chat_id'])
        drafts.save(draft_id,store.digest(payload),updated)
    authority.require(identity['chat_id'])
    applied=decision(dict(action='draft_accept',identity=identity,draft_id=draft_id,
        expected_revision=payload['base_revision'],request_id='auto_'+store.digest(args)[:48]),
        core,store,ctx)
    document=draft.document
    document['revision']=applied['revision']
    ids=set(scope['context']['ids'])|({e['id'] for e in document['elements']}-
                                     {e['id'] for e in base['elements']})
    report=core.diagnose(document)
    issues=[row for row in report['issues'] if row['element_id'] in ids]
    return dict(applied,state='APPLIED',base_revision=payload['base_revision'],
        base_digest=payload['base_digest'],summary=core.read(document),
        diagnostics=dict(report,issues=issues,omitted_issues=len(report['issues'])-len(issues)))


def build_completion(_read_files):
    return complete
