"""Trusted native graphics commands; no project-file writes or provider authority."""
import copy
from hashlib import sha256
from python.kernel.errors import AppError
from .domain.document import identifier, new_document
from .domain.generators import descriptors
from .domain.raster import composite
from .domain.document import packed
from .session import Session, restore


def fail(message, code='invalid_input'):
    raise AppError(code, message)


def state(checkpoint, session):
    doc = session.document
    return dict(identity=copy.deepcopy(session.identity), name=doc['name'], revision=doc['revision'],
        width=doc['width'], height=doc['height'], dirty=checkpoint['dirty'], closed=session.closed,
        can_undo=bool(checkpoint['session']['undo']), can_redo=bool(checkpoint['session']['redo']),
        source_path=checkpoint.get('source_path', ''), recovered=checkpoint.get('recovered', False))


def get(args, store):
    identity = args['identity']
    fields = {'project_id', 'chat_id', 'session_id', 'document_id'}
    if not isinstance(identity, dict) or set(identity) != fields: fail('Complete graphics identity required.')
    for value in identity.values(): identifier(value)
    if identity['project_id'] != store.project_id: fail('Foreign graphics project.', 'conflict')
    checkpoint = store.load(identity['document_id'])
    if checkpoint is None: fail('Graphics session not found.', 'not_found')
    session = restore(checkpoint['session'])
    if session.identity != identity or session.closed: fail('Closed, foreign or reopened graphics session.', 'conflict')
    return checkpoint, session


def create(args, store):
    request, chat = identifier(args['request_id']), identifier(args['chat_id'])
    suffix = sha256((store.project_id+':'+chat+':'+request).encode()).hexdigest()[:32]
    document_id, session_id = 'art_'+suffix, 'graphics_'+suffix
    creation = {k: v for k, v in args.items() if k != 'action'}
    previous = store.load(document_id)
    if previous is not None:
        session = restore(previous['session'])
        if previous['creation'] != creation or session.closed: fail('Graphics creation request ID reused.', 'conflict')
        return state(previous, session)
    if sum(not restore(store.load(k)['session']).closed for k in store.ids()) >= 8:
        fail('Close an unused graphics session; eight-session limit.', 'unavailable')
    doc = new_document(document_id, args['name'], args['width'], args['height'])
    session = Session(doc, dict(project_id=store.project_id, chat_id=chat,
                               session_id=session_id, document_id=document_id))
    checkpoint = dict(session=session.checkpoint(), creation=creation, dirty=False)
    store.save(document_id, None, checkpoint)
    return state(checkpoint, session)


def execute(args, store):
    action = args['action']
    if action == 'generators': return dict(items=descriptors())
    if action == 'new': return create(args, store)
    if action == 'list':
        items = []
        for key in store.ids():
            cp = store.load(key); session = restore(cp['session'])
            if not session.closed: items.append(state(cp, session))
        return dict(items=items)
    before, session = get(args, store)
    if action == 'state': return state(before, session)
    if action == 'read':
        doc = session.document
        return dict(document=doc, composite=packed(composite(doc)), revision=doc['revision'])
    expected, request = args['expected_revision'], identifier(args['request_id'])
    if action == 'batch': session.transact(session.identity, expected, request, args['operations'])
    elif action in ('undo', 'redo'): session.history(session.identity, expected, request, action)
    else:
        session._revision(expected)
        if action == 'close':
            if type(args['discard']) is not bool: fail('Explicit discard decision required.')
            if before['dirty'] and not args['discard']: fail('Unsaved graphics; save or explicitly discard.', 'denied')
            session.closed = True
        else:
            fresh = 'graphics_'+sha256((session.identity['session_id']+':'+request).encode()).hexdigest()[:32]
            session.identity = dict(session.identity, session_id=fresh)
            if action == 'bind_chat': session.identity['chat_id'] = identifier(args['chat_id'])
    after = dict(before, session=session.checkpoint(), dirty=before['dirty'] or action in ('batch', 'undo', 'redo'))
    if action == 'reopen': after['recovered'] = True
    if action == 'bind_chat': after['publications'] = {}
    store.save(session.identity['document_id'], store.digest(before), after)
    return state(after, session)
