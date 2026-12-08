"""Animation-specific consent and bounded MCP calls over the existing Graphics lease."""
from copy import deepcopy
from time import time
from uuid import uuid4
from python.kernel.errors import AppError
from python.modules.graphics.shared.history import fingerprint
from .commands import get, fail
from .context import context


FIELDS = {'mcp_list': set(), 'mcp_prepare': {'identity', 'expected_revision', 'connection_id', 'request_id'},
          'mcp_decision': {'identity', 'connection_id', 'ticket_id', 'approved'}}


def execute(args, store, ctx):
    links = ctx.port('animation_links'); action = args['action']
    if action == 'mcp_list':
        return dict(items=[{k: row[k] for k in ('connection_id', 'client', 'project_id')}
            for id in links.ids() if (row := links.load(id))['status'] == 'connected' and links.live(id)])
    _, session = get(args, store); id = args['connection_id']; row = links.load(id)
    if not row or row['status'] != 'connected' or not links.live(id): fail('Animation MCP connection is not live.', 'unavailable')
    current = context(session.document, session.identity); before = store.digest(row); now = time()
    if action == 'mcp_prepare':
        if args['expected_revision'] != current['revision']: fail('Animation changed; refresh first.', 'stale_plan')
        digest = fingerprint(args); previous = row['grant']
        if previous and previous['scope'].get('prepare_request_id') == args['request_id']:
            if previous['scope'].get('prepare_fingerprint') != digest: fail('MCP request ID reused.', 'conflict')
            return deepcopy(previous)
        if previous and previous['status'] in ('prepared', 'approved'): fail('Another MCP consent is active.', 'conflict')
        scope = dict(ticket_id=uuid4().hex, draft_id='anim_'+uuid4().hex, context=current,
            transport='mcp', connection_id=id, prepare_request_id=args['request_id'], prepare_fingerprint=digest,
            recipient=dict(kind='local_mcp', client=row['client'], connection_id=id, images=True,
                onward='MCP client controls its provider and onward transmission; endpoint not attested.'))
        row['grant'] = dict(status='prepared', scope=scope, created_at=now, approved_at=0, expires_at=now+600, calls={})
    else:
        grant = row['grant']
        if not grant or grant['scope']['ticket_id'] != args['ticket_id'] or type(args['approved']) is not bool:
            fail('Foreign animation MCP decision/ticket.', 'conflict')
        if grant['scope']['context']['identity'] != session.identity: fail('Animation session changed.', 'conflict')
        if args['approved']:
            if grant['scope']['context'] != current: fail('Approved animation changed.', 'stale_plan')
            if grant['status'] == 'approved': return deepcopy(grant)
            if grant['status'] != 'prepared' or not grant['created_at'] <= now < grant['expires_at']:
                fail('Animation MCP approval expired or revoked.', 'conflict')
            grant.update(status='approved', approved_at=now, expires_at=now+300)
        else: grant['status'] = 'revoked'
    row['updated_at'] = now; links.save(id, before, row)
    return deepcopy(row['grant'])


def require(scope, store, ctx, args):
    if scope.get('transport') != 'mcp': return
    links = ctx.port('animation_links'); row = links.load(scope['connection_id']); grant = row.get('grant') if row else None
    if (not row or row['status'] != 'connected' or not links.live(scope['connection_id']) or not grant or
        grant['status'] != 'approved' or grant['scope'] != scope or not grant['approved_at'] <= time() < grant['expires_at']):
        fail('Animation MCP consent is expired/revoked/disconnected.', 'denied')
    request = args['request_id']; digest = store.digest(args)
    if request in grant['calls']:
        if grant['calls'][request] != digest: fail('Animation request ID reused with other input.', 'conflict')
        return
    if len(grant['calls']) >= 32 or (len(grant['calls']) >= 31 and args['command'] not in ('draft_offer', 'draft_reject')):
        fail('Animation MCP command budget exhausted; reserve final command.', 'unavailable')
    before = store.digest(row); grant['calls'][request] = digest; row['updated_at'] = time()
    links.save(scope['connection_id'], before, row)
