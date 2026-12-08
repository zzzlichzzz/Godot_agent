"""Native animation sessions. Store WAL precedes every visible private transition."""
import copy
from hashlib import sha256
from python.kernel.errors import AppError
from python.modules.graphics.shared.document import identifier, packed
from python.modules.graphics.shared.raster import composite
from .domain.document import new_document
from .session import Session, restore


def fail(message, code='invalid_input'):
    raise AppError(code, message)


def state(checkpoint, session):
    doc = session.document
    return dict(identity=copy.deepcopy(session.identity), name=doc['name'], revision=doc['revision'],
        width=doc['width'], height=doc['height'], frames=len(doc['frames']), loop=doc['loop'],
        duration_ms=sum(v['duration_ms'] for v in doc['frames']), dirty=checkpoint['dirty'], closed=session.closed,
        can_undo=bool(checkpoint['session']['undo']), can_redo=bool(checkpoint['session']['redo']),
        source_path=checkpoint.get('source_path', ''), recovered=checkpoint.get('recovered', False))


def get(args, store, allow_closed=False):
    identity = args['identity']
    if not isinstance(identity, dict) or set(identity) != {'project_id', 'chat_id', 'session_id', 'document_id'}:
        fail('Complete animation identity required')
    for value in identity.values(): identifier(value)
    if identity['project_id'] != store.project_id: fail('Foreign animation project', 'conflict')
    checkpoint = store.load(identity['document_id'])
    if checkpoint is None: fail('Animation session not found', 'not_found')
    session = restore(checkpoint['session'])
    if session.identity != identity or (session.closed and not allow_closed): fail('Closed/foreign/reopened animation session', 'conflict')
    return checkpoint, session


def create(args, store):
    request, chat = identifier(args['request_id']), identifier(args['chat_id'])
    suffix = sha256((store.project_id+':'+chat+':'+request).encode()).hexdigest()[:32]
    id = 'anim_'+suffix; creation = {k: v for k, v in args.items() if k != 'action'}
    previous = store.load(id)
    if previous:
        session = restore(previous['session'])
        if previous['creation'] != creation or session.closed: fail('Animation creation request reused', 'conflict')
        return state(previous, session)
    if sum(not store.load(k)['session']['closed'] for k in store.ids()) >= 8:
        fail('Close an unused animation; eight-session limit', 'unavailable')
    doc = new_document(id, args['name'], args['width'], args['height'])
    session = Session(doc, dict(project_id=store.project_id, chat_id=chat, session_id='animation_'+suffix, document_id=id))
    cp = dict(session=session.checkpoint(), creation=creation, dirty=False)
    store.save(id, None, cp)
    return state(cp, session)


def execute(args, store):
    action = args['action']
    if action == 'new': return create(args, store)
    if action == 'list':
        return dict(items=[state(cp, restore(cp['session'])) for k in store.ids()
            if not (cp := store.load(k))['session']['closed']])
    action = args['action']
    before, session = get(args, store, allow_closed=action == 'reopen')
    if action == 'state': return state(before, session)
    if action == 'read':
        doc = session.document
        return dict(document=doc, composites=[packed(composite(v['image'])) for v in doc['frames']], revision=doc['revision'])
    expected, request = args['expected_revision'], identifier(args['request_id'])
    if action == 'batch': session.transact(session.identity, expected, request, args['operations'])
    elif action in ('undo', 'redo'): session.history(session.identity, expected, request, action)
    else:
        session._revision(expected)
        if action == 'close':
            if type(args['discard']) is not bool: fail('Explicit discard boolean required')
            if before['dirty'] and not args['discard']: fail('Save or explicitly discard animation', 'denied')
            session.closed = True
        elif action == 'reopen':
            if not session.closed: fail('Animation session is already open.', 'conflict')
            session.closed = False
            fresh = 'animation_'+sha256((session.identity['session_id']+':'+request).encode()).hexdigest()[:32]
            session.identity = dict(session.identity, session_id=fresh)
        else:
            fresh = 'animation_'+sha256((session.identity['session_id']+':'+request).encode()).hexdigest()[:32]
            session.identity = dict(session.identity, session_id=fresh)
            if action == 'bind_chat': session.identity['chat_id'] = identifier(args['chat_id'])
    after = dict(before, session=session.checkpoint(), dirty=before['dirty'] or action in ('batch', 'undo', 'redo'))
    if action == 'reopen': after['recovered'] = True
    if action == 'bind_chat': after['publications'] = {}
    store.save(session.identity['document_id'], store.digest(before), after)
    return state(after, session)
