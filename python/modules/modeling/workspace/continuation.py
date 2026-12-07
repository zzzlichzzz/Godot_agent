"""Native-pinned continuation of one private draft; never an AI authority issuer."""
from copy import deepcopy
from .commands import fail


def content_digest(store,payload):
    return store.digest({key:value for key,value in payload.items() if key not in ('scope','updated_at')})


def prepare(previous,context,core,store,drafts,connection_id):
    if not previous:
        return None
    old=previous['scope']
    payload=drafts.load(old['draft_id'])
    if payload is None or payload.get('status')!='open':
        return None
    if (old.get('transport')!='mcp' or old.get('connection_id')!=connection_id or
            payload.get('owner')!=context['identity'] or payload.get('scope')!=old):
        fail('Предыдущий draft принадлежит другой identity или точному scope.','denied')
    if old['context']!=context:
        fail('Контекст изменился; продолжение прежнего draft не разрешено.','stale_plan')
    if payload.get('completion_request') is not None:
        fail('Начатое завершение draft требует исходного recovery, не перепривязки.','conflict')
    draft=core.restore(payload['checkpoint'])
    if (draft.identity.get('draft_id')!=old['draft_id'] or
            payload['base_revision']!=context['revision'] or
            dict(core.context(payload['checkpoint']['base_document'],context['ids'],context['fields']),
                 identity=context['identity'])!=context):
        fail('Исходный checkpoint продолжения не совпадает с рабочим контекстом.','stale_plan')
    core.check_scope(payload['checkpoint']['base_document'],draft.document,context['ids'],context['fields'])
    return dict(draft_id=old['draft_id'],revision=draft.document['revision'],
                source_digest=store.digest(payload),content_digest=content_digest(store,payload))


def validate(grant,store,drafts):
    scope=grant['scope']
    pin=scope['continuation']
    payload=drafts.load(scope['draft_id'])
    if (payload is None or payload.get('status')!='open' or
            payload.get('owner')!=scope['context']['identity'] or
            payload.get('completion_request') is not None or content_digest(store,payload)!=pin['content_digest']):
        fail('Содержимое draft изменилось после предпросмотра продолжения.','stale_plan')
    if payload.get('scope')==scope:
        if payload.get('updated_at')!=grant['approved_at'] or not grant['approved_at']:
            fail('Перепривязка draft не совпадает с сохранённым native-решением.','stale_plan')
    elif store.digest(payload)!=pin['source_digest']:
        fail('Draft scope изменился после предпросмотра продолжения.','stale_plan')
    return payload


def activate(grant,store,drafts):
    payload=validate(grant,store,drafts)
    scope=grant['scope']
    if payload.get('scope')!=scope:
        drafts.save(scope['draft_id'],scope['continuation']['source_digest'],
                    dict(payload,scope=deepcopy(scope),updated_at=grant['approved_at']))
