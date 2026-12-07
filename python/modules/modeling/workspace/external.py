"""Native-only exact-text consent for a single real local MCP connection."""
from copy import deepcopy
from time import time
from uuid import uuid4
from .commands import get,fail,opaque
from . import continuation

FIELDS={
    'mcp_list':set(),
    'mcp_prepare':{'identity','expected_revision','connection_id','ids','fields','request_id'},
    'mcp_decision':{'identity','connection_id','ticket_id','approved'},
}


def reply(grant):
    return dict(scope=deepcopy(grant['scope']),status=grant['status'],expires_at=grant['expires_at'])


def execute(args,core,store,ctx):
    action=args['action']
    required={'action'}|FIELDS[action]
    optional={'continue_previous'} if action=='mcp_prepare' else set()
    if not required<=set(args)<=required|optional:fail('Неверные поля native MCP consent.')
    if 'continue_previous' in args and type(args['continue_previous']) is not bool:
        fail('continue_previous требует явный boolean native-выбора.')
    links=ctx.port('modeling_links')
    if action=='mcp_list':
        items=[]
        for id in links.ids():
            row=links.load(id)
            if row['status']=='connected' and links.live(id):
                items.append({k:row[k] for k in ('connection_id','client','project_id')})
        return dict(items=items)
    _,session=get(args,core,store)
    id=args['connection_id']
    row=links.load(id)
    if row is None or row['status']!='connected' or not links.live(id):
        fail('Это MCP-соединение закрыто или не подключено к данному профилю.','unavailable')
    before=store.digest(row)
    now=time()
    if action=='mcp_prepare':
        opaque(args['request_id'])
        fingerprint=store.digest(args)
        previous=row['grant']
        if previous and previous['scope'].get('prepare_request_id')==args['request_id']:
            if previous['scope'].get('prepare_fingerprint')!=fingerprint:
                fail('MCP prepare request ID уже использован с другим телом.','conflict')
            return reply(previous)
        if args['expected_revision']!=session.document['revision']:
            fail('Показанная ревизия изменилась.','stale_plan')
        context=dict(core.context(session.document,args['ids'],args['fields']),identity=session.identity)
        resume=(continuation.prepare(previous,context,core,store,ctx.port('modeling_drafts'),id)
                if args.get('continue_previous') else None)
        scope=dict(ticket_id=uuid4().hex,draft_id=resume['draft_id'] if resume else 'mcp_'+uuid4().hex,context=context,
            transport='mcp',connection_id=id,prepare_request_id=args['request_id'],prepare_fingerprint=fingerprint,
            recipient=dict(kind='local_mcp',client=row['client'],connection_id=id,images=False,
                onward='MCP client controls its provider and onward transmission; endpoint is not attested.'))
        if resume:scope['continuation']=resume
        row['grant']=dict(status='prepared',scope=scope,created_at=now,approved_at=0,
                          expires_at=now+600,calls={})
    else:
        grant=row['grant']
        if (not grant or grant['scope'].get('ticket_id')!=args['ticket_id'] or
            grant['scope']['context'].get('identity')!=session.identity or type(args['approved']) is not bool):
            fail('Отдельное согласие принадлежит другой сессии или ticket.','conflict')
        if args['approved']:
            current=dict(core.context(session.document,grant['scope']['context']['ids'],
                         grant['scope']['context']['fields']),identity=session.identity)
            if current!=grant['scope']['context']:fail('Одобренный контекст изменился.','stale_plan')
            if grant['status'] in ('approved','offered'):
                return reply(grant)
            if grant['status']!='prepared' or not grant['created_at']<=now<grant['expires_at']:
                fail('Согласие отозвано или истекло; подготовьте новое.','conflict')
            if 'continuation' in grant['scope']:
                drafts=ctx.port('modeling_drafts')
                continuation.validate(grant,store,drafts)
                if not grant['approved_at']:
                    # Persist the fixed decision/deadline before touching a private draft.
                    # Prepared remains undisclosed until both durable records are ready.
                    grant.update(approved_at=now,expires_at=now+120)
                    row['updated_at']=now
                    links.save(id,before,row)
                    before=store.digest(row)
                continuation.activate(grant,store,drafts)
                grant['status']='approved'
            else:grant.update(status='approved',approved_at=now,expires_at=now+120)
        else:grant['status']='revoked'
    row['updated_at']=now
    links.save(id,before,row)
    return reply(row['grant'])
