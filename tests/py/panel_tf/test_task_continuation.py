"""A committed step continues the same task through the normal preview boundary."""
from tests.py.panel_tf.test_bug014_chat_turn import _setup_browser_chat
from tests.py.panel_tf.test_control_envelope import panel_body
from tests.py.transfer_t1.test_write import client, physical
from tests.py.panel_tf.tf6_fixture import cold_tf6


def test_initial_read_approval_does_not_trigger_continuation_clarification(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    cid = app.extensions['native_references'].state.STATE['current_chat_id']
    calls = []
    def send(self, prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return dict(text='Need to inspect the seed file.', action={
                'action': 'read_file', 'path': 'res://manual_task/read_me.txt'})
        return dict(text='The seed says hello.', action=None)
    monkeypatch.setattr(BrowserBackend, 'send', send)

    def post(path, **extra):
        fields = {'chat_id': cid}
        fields.update(extra)
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        return http.post(path, json=body, headers=headers)

    offered = post('/chat', prompt='Read the seed file').json
    ticket = offered['read_request']
    result = post('/chat/read/decision', request_id=ticket['id'], approved=True).json

    assert result['response'] == 'The seed says hello.'
    assert not result.get('continuation') and not result.get('task_warning')
    assert len(calls) == 2


def test_approved_read_during_continuation_keeps_continuation_state(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    refs = app.extensions['native_references']
    cid = refs.state.STATE['current_chat_id']
    url = 'https://chat.deepseek.com/a/chat/s/continuation-read-approval'
    driver = app.extensions['godot_session'].gateway.current_driver()
    driver.current_url = url
    refs.routes.chat_store.update_chat(str(state), cid, url=url)
    action = dict(action='transaction', operations=[dict(
        action='create_file', path='res://read-continuation.gd', content='extends Node\n')])
    calls = []
    def send(self, prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return dict(text='First write.', action=action)
        if len(calls) == 2:
            return dict(text='Need to inspect the seed.', action={
                'action': 'read_file', 'path': 'res://manual_task/read_me.txt'})
        if len(calls) == 3:
            return dict(text='The seed was inspected.', action=None)
        return dict(text='The task is complete.\n===TASK_DONE===\n===DONE===', action=None)
    monkeypatch.setattr(BrowserBackend, 'send', send)

    def post(path, **extra):
        fields = {'chat_id': cid}
        fields.update(extra)
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        return http.post(path, json=body, headers=headers)

    preview = post('/chat', prompt='Inspect the seed and make a file').json
    assert preview.get('pending_confirmation'), preview
    receipt = post('/chat/confirm_action', approved=True).json
    offered = post('/chat/continue', **receipt['continuation_request']).json
    assert offered['read_request']['action']['path'] == 'res://manual_task/read_me.txt'
    assert calls[1].startswith('Inspect the seed and make a file')
    result = post('/chat/read/decision', request_id=offered['read_request']['id'], approved=True)

    assert result.status_code == 200 and result.json.get('task_completed') is True, result.json
    assert result.json['answer'] == 'The task is complete.'
    assert len(calls) == 4 and app.extensions['godot_session'].task is None
    assert (project / 'read-continuation.gd').read_bytes() == b'extends Node\n'


def test_committed_write_returns_next_action_preview_instead_of_discarding_it(
        client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    refs = app.extensions['native_references']
    cid = refs.state.STATE['current_chat_id']
    url = 'https://chat.deepseek.com/a/chat/s/continuation-test'
    driver = app.extensions['godot_session'].gateway.current_driver()
    driver.current_url = url
    refs.routes.chat_store.update_chat(str(state), cid, url=url)
    first = dict(action='transaction', operations=[dict(
        action='create_file', path='res://first.gd', content='extends Node\n')])
    second = dict(action='transaction', operations=[dict(
        action='create_file', path='res://second.gd', content='extends Node2D\n')])
    calls = []

    def send(self, prompt, **kwargs):
        calls.append(prompt)
        return dict(text='Следующий шаг.' if len(calls) == 2 else 'Первый шаг.',
                    action=first if len(calls) == 1 else second)

    monkeypatch.setattr(BrowserBackend, 'send', send)
    before = physical(project)

    def post(path, **extra):
        fields={'chat_id':cid};fields.update(extra)
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        return http.post(path, json=body, headers=headers)

    preview = post('/chat', prompt='Сделай маленькую игру с несколькими файлами')
    assert preview.status_code == 200 and preview.json['pending_confirmation'], preview.json
    plan = preview.json['preview']
    blocked = post('/chats/new', kind='site', site_id='deepseek')
    assert blocked.status_code == 409 and 'pending' in blocked.json['error'].lower()
    assert app.extensions['godot_session'].pending['plan_id'] == plan['plan_id']
    receipt = post('/chat/confirm', approved=True,
                   plan_id=plan['plan_id'], digest=plan['digest'])
    assert receipt.status_code == 200 and receipt.json['state'] == 'COMMITTED', receipt.json
    ticket = receipt.json['continuation_request']
    result = post('/chat/continue', **ticket)
    assert result.status_code == 200, result.json
    assert result.json.get('continuation') is True, result.json
    assert result.json.get('pending_confirmation') is True, result.json
    assert result.json['pending_action']['action'] == 'transaction'
    assert len(calls) == 2 and 'Сделай маленькую игру' in calls[1]
    assert (project / 'first.gd').read_bytes() == b'extends Node\n'
    assert not (project / 'second.gd').exists()
    assert physical(project) != before


def test_incomplete_continuation_gets_one_clarification_without_claiming_prior_write_was_undone(
        client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    refs = app.extensions['native_references']
    cid = refs.state.STATE['current_chat_id']
    url = 'https://chat.deepseek.com/a/chat/s/clarification-test'
    driver = app.extensions['godot_session'].gateway.current_driver()
    driver.current_url = url
    refs.routes.chat_store.update_chat(str(state), cid, url=url)
    action = dict(action='transaction', operations=[dict(
        action='create_file', path='res://saved.gd', content='extends Node\n')])
    calls = []

    def send(self, prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return dict(text='Сохраняю первый шаг.', action=action)
        return dict(text='Продолжение пока не завершено.', action=None)

    monkeypatch.setattr(BrowserBackend, 'send', send)

    def post(path, **extra):
        fields = {'chat_id': cid}
        fields.update(extra)
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        return http.post(path, json=body, headers=headers)

    preview = post('/chat', prompt='Подготовь несколько файлов').json
    receipt = post('/chat/confirm', approved=True,
                   plan_id=preview['preview']['plan_id'], digest=preview['preview']['digest']).json
    result = post('/chat/continue', **receipt['continuation_request'])

    assert result.status_code == 200, result.json
    assert len(calls) == 3
    assert 'Не удалось подтвердить завершение' in result.json['answer']
    assert 'Ранее подтверждённые изменения сохранены' in result.json['answer']
    assert 'файлы не изменены' not in result.json['answer']
    assert (project / 'saved.gd').read_bytes() == b'extends Node\n'


def test_expired_continuation_ticket_is_rejected_and_invalidates_task(client, cold_tf6, monkeypatch):
    import time
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    refs = app.extensions['native_references']
    cid = refs.state.STATE['current_chat_id']
    url = 'https://chat.deepseek.com/a/chat/s/continuation-expiry'
    driver = app.extensions['godot_session'].gateway.current_driver()
    driver.current_url = url
    refs.routes.chat_store.update_chat(str(state), cid, url=url)
    action = dict(action='transaction', operations=[dict(
        action='create_file', path='res://expiry.gd', content='extends Node\n')])
    monkeypatch.setattr(BrowserBackend, 'send', lambda self, prompt, **kwargs:
                        dict(text='Next step', action=action))

    def post(path, **extra):
        fields = {'chat_id': cid}
        fields.update(extra)
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        return http.post(path, json=body, headers=headers)

    preview = post('/chat', prompt='Create more files').json
    receipt = post('/chat/confirm', approved=True, plan_id=preview['preview']['plan_id'],
                   digest=preview['preview']['digest']).json
    ticket = receipt['continuation_request']
    session = app.extensions['godot_session']
    session.continuation_ticket = (ticket, time.monotonic() - 1)

    response = post('/chat/continue', **ticket)
    assert response.status_code == 409 and session.task is None
    assert (project / 'expiry.gd').read_bytes() == b'extends Node\n'


def test_explicit_task_done_ends_only_after_the_committed_step(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    refs = app.extensions['native_references']
    cid = refs.state.STATE['current_chat_id']
    url = 'https://chat.deepseek.com/a/chat/s/continuation-done'
    driver = app.extensions['godot_session'].gateway.current_driver()
    driver.current_url = url
    refs.routes.chat_store.update_chat(str(state), cid, url=url)
    action = dict(action='transaction', operations=[dict(
        action='create_file', path='res://finished.gd', content='extends Node\n')])
    calls = []

    def send(self, prompt, **kwargs):
        calls.append(prompt)
        return (dict(text='Step prepared.', action=action) if len(calls) == 1 else
                dict(text='Everything is complete.\n===TASK_DONE===\n===DONE===', action=None))

    monkeypatch.setattr(BrowserBackend, 'send', send)

    def post(path, **extra):
        fields = {'chat_id': cid}
        fields.update(extra)
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        return http.post(path, json=body, headers=headers)

    preview = post('/chat', prompt='Complete the small task').json
    receipt = post('/chat/confirm', approved=True, plan_id=preview['preview']['plan_id'],
                   digest=preview['preview']['digest']).json
    response = post('/chat/continue', **receipt['continuation_request'])

    assert response.status_code == 200 and response.json.get('task_completed') is True
    assert response.json['answer'] == 'Everything is complete.'
    assert app.extensions['godot_session'].task is None and len(calls) == 2
    assert (project / 'finished.gd').read_bytes() == b'extends Node\n'


def test_cancellation_stops_continuation_without_undoing_confirmed_step(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    refs = app.extensions['native_references']
    cid = refs.state.STATE['current_chat_id']
    url = 'https://chat.deepseek.com/a/chat/s/continuation-stop'
    driver = app.extensions['godot_session'].gateway.current_driver()
    driver.current_url = url
    refs.routes.chat_store.update_chat(str(state), cid, url=url)
    session = app.extensions['godot_session']
    first = dict(action='transaction', operations=[dict(
        action='create_file', path='res://saved-stop.gd', content='extends Node\n')])
    second = dict(action='transaction', operations=[dict(
        action='create_file', path='res://never-applied.gd', content='extends Node2D\n')])
    calls = []

    def send(self, prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return dict(text='First step.', action=first)
        session.turns.stop(None)
        return dict(text='A later step.', action=second)

    monkeypatch.setattr(BrowserBackend, 'send', send)

    def post(path, **extra):
        fields = {'chat_id': cid}
        fields.update(extra)
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        return http.post(path, json=body, headers=headers)

    preview = post('/chat', prompt='Create two files').json
    receipt = post('/chat/confirm', approved=True, plan_id=preview['preview']['plan_id'],
                   digest=preview['preview']['digest']).json
    stopped = post('/chat/continue', **receipt['continuation_request'])

    assert stopped.status_code == 409 and stopped.json.get('stopped') is True
    assert session.task is None and session.pending is None and session.continuation_ticket is None
    assert (project / 'saved-stop.gd').read_bytes() == b'extends Node\n'
    assert not (project / 'never-applied.gd').exists()


def test_successful_chat_open_invalidates_continuation_ticket(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    refs = app.extensions['native_references']
    cid = refs.state.STATE['current_chat_id']
    url = 'https://chat.deepseek.com/a/chat/s/continuation-navigation'
    driver = app.extensions['godot_session'].gateway.current_driver()
    driver.current_url = url
    refs.routes.chat_store.update_chat(str(state), cid, url=url)
    action = dict(action='transaction', operations=[dict(
        action='create_file', path='res://saved-navigation.gd', content='extends Node\n')])
    monkeypatch.setattr(BrowserBackend, 'send', lambda self, prompt, **kwargs:
                        dict(text='Step prepared.', action=action))

    def post(path, **extra):
        fields = {'chat_id': cid}
        fields.update(extra)
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        return http.post(path, json=body, headers=headers)

    preview = post('/chat', prompt='Create a file').json
    receipt = post('/chat/confirm', approved=True, plan_id=preview['preview']['plan_id'],
                   digest=preview['preview']['digest']).json
    assert 'continuation_request' in receipt

    assert app.extensions['godot_session'].pending is None
    navigated = post('/chats/open', id=cid)
    session = app.extensions['godot_session']
    assert navigated.status_code == 200, navigated.json
    assert session.task is None and session.continuation_ticket is None
    assert session.ticket is None and session.report_ticket is None
    assert (project / 'saved-navigation.gd').read_bytes() == b'extends Node\n'


def test_eighth_confirmed_step_stops_chain_without_another_ticket(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    refs = app.extensions['native_references']
    cid = refs.state.STATE['current_chat_id']
    url = 'https://chat.deepseek.com/a/chat/s/continuation-limit'
    driver = app.extensions['godot_session'].gateway.current_driver()
    driver.current_url = url
    refs.routes.chat_store.update_chat(str(state), cid, url=url)
    action = dict(action='transaction', operations=[dict(
        action='create_file', path='res://eighth-step.gd', content='extends Node\n')])
    monkeypatch.setattr(BrowserBackend, 'send', lambda self, prompt, **kwargs:
                        dict(text='Step prepared.', action=action))

    def post(path, **extra):
        fields = {'chat_id': cid}
        fields.update(extra)
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        return http.post(path, json=body, headers=headers)

    preview = post('/chat', prompt='Complete the task').json
    session = app.extensions['godot_session']
    session.task['steps'] = 7
    receipt = post('/chat/confirm', approved=True, plan_id=preview['preview']['plan_id'],
                   digest=preview['preview']['digest'])

    assert receipt.status_code == 200 and receipt.json.get('continuation_limit') is True
    assert 'continuation_request' not in receipt.json
    assert session.task is None and session.continuation_ticket is None
    assert (project / 'eighth-step.gd').read_bytes() == b'extends Node\n'


def test_task_completion_marker_is_explicit_terminal_and_outside_fences():
    from python.substrate.llm.parsers.panel_frame import _terminal, task_done
    from python.modules.assistant.write.operations.turn import task_done as result_task_done

    assert task_done('Готово.\n===TASK_DONE===\n===DONE===')
    assert not task_done('===TASK_DONE===')
    assert not task_done('```\n===TASK_DONE===\n===DONE===')
    assert not result_task_done({'state': 'pending_confirmation'}, {'task_done': True, 'done': True})['task_done']

    proposal = ('```agent_action\n{"action":"list_files","max_entries":1}\n```\n'
                '===TASK_DONE===\n===DONE===')
    _, block = _terminal(proposal)
    assert block and 'TASK_DONE' not in block[1]
    _, original_block = _terminal(proposal, canonicalize=False)
    assert original_block and 'TASK_DONE' not in original_block[1]
