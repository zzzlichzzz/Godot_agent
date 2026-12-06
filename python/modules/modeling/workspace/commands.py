"""Application transitions. Store commits intent before any state is published."""
from hashlib import sha256
from python.kernel.errors import AppError

ALLOWED = {
    'list':set(), 'new':{'request_id','name','chat_id'},
    'state':{'identity'}, 'read':{'identity','query'}, 'meshes':{'identity','ids'},
    'batch':{'identity','expected_revision','request_id','operations'},
    'undo':{'identity','expected_revision','request_id'}, 'redo':{'identity','expected_revision','request_id'},
    'close':{'identity','expected_revision','request_id','discard'},
    'reopen':{'identity','expected_revision','request_id'}}


def fail(message, kind='invalid_input'):
    raise AppError(kind, message)


def opaque(value):
    if not isinstance(value, str) or not 1<=len(value)<=64 or any(
            not (c.isascii() and (c.isalnum() or c in '_-')) for c in value):
        fail('Ожидается непрозрачный ID длиной 1–64.')
    return value


def get(args, core, store):
    identity = args['identity']
    if not isinstance(identity, dict) or set(identity)!={'project_id','chat_id','session_id','model_id'}:
        fail('Требуется полная identity сессии.')
    if identity['project_id']!=store.project_id:
        fail('Сессия принадлежит другому проекту.', 'conflict')
    opaque(identity['session_id'])
    checkpoint = store.load(opaque(identity['model_id']))
    if checkpoint is None:
        fail('Сессия моделирования не найдена.', 'not_found')
    session = core.restore(checkpoint['session'])
    if session.identity!=identity or session.closed:
        fail('Сессия закрыта, переоткрыта или принадлежит другому чату.', 'conflict')
    return checkpoint, session


def state(core, checkpoint, session):
    raw = checkpoint['session']
    return dict(identity=session.identity, summary=core.read(session.document),
                dirty=checkpoint['dirty'], can_undo=bool(raw['undo']), can_redo=bool(raw['redo']),
                recovered=checkpoint.get('recovered', False),source_path=checkpoint.get('source_path',''))


def create(args, core, store):
    request_id, chat = opaque(args['request_id']), opaque(args['chat_id'])
    session_id = 'session_'+sha256((store.project_id+':'+chat+':'+request_id).encode()).hexdigest()[:32]
    model_id = 'model_'+session_id[8:]
    previous = store.load(model_id)
    creation = dict(request_id=request_id, chat_id=chat, name=args['name'])
    if previous is not None:
        if previous['creation']!=creation:
            fail('Request ID уже использован с другим содержимым.', 'conflict')
        session = core.restore(previous['session'])
        if session.closed:
            fail('Сессия закрыта; используйте новый request ID.', 'conflict')
        return state(core, previous, session)
    active = [id for id in store.ids() if not store.load(id)['session']['closed']]
    if len(active)>=8:
        fail('Лимит: 8 рабочих сессий. Закройте ненужные.', 'unavailable')
    document = core.new(model_id, args['name'])
    session = core.session(document, dict(project_id=store.project_id,chat_id=chat,
                                         session_id=session_id,model_id=model_id))
    checkpoint = dict(session=core.checkpoint(session), dirty=False, creation=creation)
    store.save(model_id, None, checkpoint)
    return state(core, checkpoint, session)


def execute(args, core, store):
    if not isinstance(args, dict) or not isinstance(args.get('action'),str):
        fail('Требуется действие моделирования.')
    action = args['action']
    if action not in ALLOWED or set(args)!={'action'} | ALLOWED[action]:
        fail('Неизвестное действие или неверные поля; обновите контракт клиента.')
    if action=='list':
        rows = []
        for id in store.ids():
            cp = store.load(id)
            session = core.restore(cp['session'])
            if not session.closed:
                rows.append(state(core, cp, session))
        return dict(items=rows)
    if action=='new':
        return create(args, core, store)
    before, session = get(args, core, store)
    if action=='state':
        return state(core, before, session)
    if action=='read':
        query = args['query']
        if not isinstance(query, dict) or set(query)-{'view','ids','fields','offset','limit','subtree','component'}:
            fail('Неизвестные поля адресного чтения.')
        if query.get('view')=='placements':
            if set(query)!={'view','ids'}:
                fail('Placements требуют только явно выбранные ids.')
            return core.placements(session.document, query['ids'])
        return core.read(session.document, **query)
    if action=='meshes':
        return core.meshes(session.document, args['ids'])
    expected = args['expected_revision']
    if action in ('reopen','close') and (type(expected) is not int or expected!=session.document['revision']):
        fail('Документ изменён; перечитайте состояние.', 'stale_plan')
    request_id = opaque(args['request_id'])
    if action=='reopen':
        # Rebinding invalidates every outstanding proposal and old client handle.
        fresh = 'session_'+sha256((session.identity['session_id']+':'+request_id).encode()).hexdigest()[:32]
        renewed = core.reopen(before['session'], fresh)
        target = dict(before, session=core.checkpoint(renewed), recovered=True)
        store.save(session.identity['model_id'], store.digest(before), target)
        return state(core, target, renewed)
    if action=='batch':
        receipt = session.transact(session.identity, expected, request_id, args['operations'])
    elif action in ('undo','redo'):
        receipt = session.history(session.identity, expected, request_id, action)
    else:
        if before['dirty'] and args['discard'] is not True:
            fail('Есть несохранённые изменения: сохраните, отмените закрытие или явно выберите Discard.', 'denied')
        session.closed = True
        receipt = dict(closed=True)
    after = dict(before, session=core.checkpoint(session), dirty=before['dirty'] or action!='close')
    store.save(session.identity['model_id'], store.digest(before), after)
    return dict(state(core, after, session), receipt=receipt)
