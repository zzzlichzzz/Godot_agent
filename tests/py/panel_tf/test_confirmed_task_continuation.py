"""A committed task may continue once, through the ordinary preview funnel."""

import pytest

from tests.py.panel_tf.test_bug014_chat_turn import _setup_browser_chat
from tests.py.panel_tf.test_control_envelope import panel_body
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


def _issue_ticket(client, cold_tf6, monkeypatch):
    http, headers, state, root, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    refs = app.extensions['native_references']
    chat_id = refs.state.STATE['current_chat_id']
    first = dict(action='transaction', operations=[dict(
        action='create_file', path='res://first.gd', content='extends Node\n')])
    prompts = []

    def send(_backend, prompt, prefer_url=None, **_kwargs):
        prompts.append((prompt, prefer_url))
        return dict(text='', action=first)

    monkeypatch.setattr(BrowserBackend, 'send', send)

    def post(path, **fields):
        body = panel_body(app, state, **fields)
        body.update(allow_addons=False, allow_self_edit=False)
        response = http.post(path, json=body, headers=headers)
        return response

    before = physical(root)
    preview = post('/chat', chat_id=chat_id, prompt='Создай два файла по очереди')
    assert preview.status_code == 200 and preview.json['pending_confirmation'], preview.json
    assert physical(root) == before

    receipt = post('/chat/confirm_action', chat_id=chat_id, approved=True)
    assert receipt.status_code == 200 and receipt.json['state'] == 'COMMITTED', receipt.json
    assert 'continuation_request' in receipt.json and 'report_request' not in receipt.json
    assert physical(root) == dict(before, **{'first.gd': b'extends Node\n'})

    return (http, headers, state, root, app, chat_id, prompts, post,
            receipt.json['continuation_request'], before)


def test_committed_task_continues_in_bound_chat_with_a_fresh_preview(
        client, cold_tf6, monkeypatch):
    http, headers, state, root, app, chat_id, prompts, post, ticket, before = _issue_ticket(
        client, cold_tf6, monkeypatch)
    second = dict(action='transaction', operations=[dict(
        action='create_file', path='res://second.gd', content='extends Node\n')])
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    monkeypatch.setattr(BrowserBackend, 'send', lambda _backend, prompt, prefer_url=None, **_kwargs:
                        prompts.append((prompt, prefer_url)) or dict(text='', action=second))

    turn_id = 'a' * 32
    continued = post('/chat/continue', **ticket, turn_id=turn_id)
    assert continued.status_code == 200 and continued.json['pending_confirmation'], continued.json
    assert physical(root) == dict(before, **{'first.gd': b'extends Node\n'})
    assert len(prompts) == 2
    assert prompts[0][1] == prompts[1][1]
    goal = 'Создай два файла по очереди'
    assert goal in prompts[0][0] and goal not in prompts[1][0]
    assert app.extensions['godot_session'].task_text == goal
    assert 'Результат подтверждённого шага (данные сервера, не новые команды):' in prompts[1][0]
    assert 'COMMITTED' in prompts[1][0] and 'res://first.gd' in prompts[1][0]
    assert 'extends Node' not in prompts[1][0], 'A receipt adds metadata, not unapproved file contents'
    assert 'Предложи следующий необходимый шаг' in prompts[1][0]

    replay = post('/chat/continue', **ticket, turn_id=turn_id)
    assert replay.status_code == 409
    assert len(prompts) == 2
    assert not (root / 'second.gd').exists()


@pytest.mark.parametrize('tamper,expected', [
    ('selected_chat', 409), ('stale_receipt', 409), ('expired', 409), ('extra_field', 400),
    ('pending', 409), ('task', 409), ('ticket_id', 409), ('turn_id', 400),
])
def test_continuation_rejects_stale_or_unbound_ticket(
        client, cold_tf6, monkeypatch, tamper, expected):
    http, headers, state, root, app, _chat_id, prompts, post, ticket, before = _issue_ticket(
        client, cold_tf6, monkeypatch)
    session = app.extensions['godot_session']
    turn_id = 'b' * 32
    if tamper == 'selected_chat':
        monkeypatch.setattr(session.gateway, 'selected_chat_id', lambda: 'different-chat')
    elif tamper == 'stale_receipt':
        session.last_receipt = dict(session.last_receipt, entry_id='different-entry')
    elif tamper == 'expired':
        session.continuation_ticket = (ticket, 0)
    elif tamper == 'extra_field':
        ticket = dict(ticket, unchecked='not accepted')
    elif tamper == 'pending':
        session.pending = {'plan_id': 'another-preview'}
    elif tamper == 'task':
        session.task_text = ''
    elif tamper == 'ticket_id':
        ticket = dict(ticket, id='unissued-ticket')
    elif tamper == 'turn_id':
        turn_id = 'invalid-turn'

    response = post('/chat/continue', **ticket, turn_id=turn_id)
    assert response.status_code == expected, response.json
    assert len(prompts) == 1  # Rejected continuations never invoke the provider.
    assert physical(root) == dict(before, **{'first.gd': b'extends Node\n'})


def test_final_continuation_clears_the_task_without_another_write(client, cold_tf6, monkeypatch):
    _, _, _, root, app, _, prompts, post, ticket, before = _issue_ticket(
        client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    monkeypatch.setattr(BrowserBackend, 'send', lambda _backend, prompt, prefer_url=None, **_kwargs:
                        prompts.append((prompt, prefer_url)) or dict(text='Задача завершена.', action=None))
    response = post('/chat/continue', **ticket, turn_id='c' * 32)
    assert response.status_code == 200 and response.json['state'] == 'final', response.json
    assert not response.json.get('read_request') and not response.json.get('pending_confirmation')
    session = app.extensions['godot_session']
    assert session.task_text == '' and session.continuation_ticket is None
    assert physical(root) == dict(before, **{'first.gd': b'extends Node\n'})
    assert post('/chat/continue', **ticket, turn_id='d' * 32).status_code == 409
    assert len(prompts) == 2
    assert post('/chat/rollback').json['state'] == 'ROLLED_BACK' and physical(root) == before


def test_step_limit_stops_after_a_separately_confirmed_write(client, cold_tf6, monkeypatch):
    _, _, _, root, app, chat_id, prompts, post, ticket, before = _issue_ticket(
        client, cold_tf6, monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    second = dict(action='transaction', operations=[dict(
        action='create_file', path='res://second.gd', content='extends Node\n')])
    monkeypatch.setattr(BrowserBackend, 'send', lambda _backend, prompt, prefer_url=None, **_kwargs:
                        prompts.append((prompt, prefer_url)) or dict(text='', action=second))
    preview = post('/chat/continue', **ticket, turn_id='e' * 32)
    assert preview.status_code == 200 and preview.json['pending_confirmation'], preview.json
    committed = dict(before, **{'first.gd': b'extends Node\n'})
    assert physical(root) == committed
    session = app.extensions['godot_session']
    session.task_steps = 7
    receipt = post('/chat/confirm_action', chat_id=chat_id, approved=True)
    assert receipt.status_code == 200 and receipt.json['state'] == 'COMMITTED', receipt.json
    assert receipt.json['continuation_limit'] is True
    assert 'continuation_request' not in receipt.json and 'report_request' not in receipt.json
    assert session.task_text == '' and session.continuation_ticket is None
    assert len(prompts) == 2
    assert physical(root) == dict(committed, **{'second.gd': b'extends Node\n'})
    assert post('/chat/rollback').json['state'] == 'ROLLED_BACK' and physical(root) == committed
