"""A task continues from real committed bytes, not its previous proposal."""
import json

from tests.py.panel_tf.test_model_command_feedback import conversation
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


def create(path, content):
    return dict(action='create_file', path='res://'+path, content=content)


def advance(post, ticket, turn='1'):
    return post('/chat/continue', id=ticket['id'], entry_id=ticket['entry_id'], turn_id=turn*32)


def test_committed_step_feedback_and_read_do_not_resend_the_task(client, cold_tf6, monkeypatch):
    goal = 'Создай маленькую игру: два скрипта и сцена, затем назначь главную сцену.'
    first = create('game.gd', 'extends Node2D\n')
    second = create('player.gd', 'extends CharacterBody2D\n')
    session, post, sent = conversation(client, cold_tf6, monkeypatch,
        [first, dict(action='read_file', path='res://game.gd'), second, 'Задача завершена.'])
    before = physical(client[1])
    response = post('/chat', prompt=goal)
    assert response.status_code == 200 and response.json['pending_confirmation'], response.json
    assert physical(client[1]) == before
    committed = post('/chat/confirm_action', approved=True)
    assert committed.status_code == 200 and committed.json['state'] == 'COMMITTED', committed.json
    assert (client[1]/'game.gd').read_bytes() == b'extends Node2D\n'
    ticket = committed.json['continuation_request']
    response = advance(post, ticket)
    assert response.status_code == 200 and response.json['read_request'], response.json
    assert goal not in sent[-1] and 'COMMITTED' in sent[-1] and 'res://game.gd' in sent[-1]
    assert 'extends Node2D' not in sent[-1], 'A receipt adds metadata, not unapproved project content'
    read = response.json['read_request']
    active = session.ticket
    assert post('/chat/read/decision', request_id='stale-ticket', approved=True).status_code == 409
    assert session.ticket == active and session.task_text == goal and len(sent) == 2
    response = post('/chat/read/decision', request_id=read['id'], approved=True)
    assert response.status_code == 200 and response.json['pending_confirmation'], response.json
    assert sent[-1].startswith('Результат чтения:\n') and goal not in sent[-1]
    assert 'COMMITTED' not in sent[-1] and session.task_text == goal
    assert 'extends Node2D' in json.loads(sent[-1].split('Результат чтения:\n')[-1])[0]['content']
    assert not (client[1]/'player.gd').exists()
    committed = post('/chat/confirm_action', approved=True)
    assert committed.json['state'] == 'COMMITTED', committed.json
    assert session.task_text == goal and len(session.task_receipts) == 2
    response = advance(post, committed.json['continuation_request'], '2')
    assert response.status_code == 200 and response.json['state'] == 'final', response.json
    assert 'res://game.gd' not in sent[-1] and 'res://player.gd' in sent[-1] and 'COMMITTED' in sent[-1]
    assert sum(goal in message for message in sent) == 1
    assert session.task_text == '' and session.continuation_ticket is None
    assert advance(post, ticket, '3').status_code == 409


def test_successive_reads_send_only_results_not_the_original_task(client, cold_tf6, monkeypatch):
    goal = 'Прочитай первую и вторую строки hero.gd, затем объясни их.'
    reads = [dict(action='read_file', path='res://hero.gd', start_line=line, end_line=line) for line in (1, 2)]
    _, post, sent = conversation(client, cold_tf6, monkeypatch, [*reads, 'Прочитано.'])
    before = physical(client[1])
    response = post('/chat', prompt=goal)
    for line in (1, 2):
        ticket = response.json['read_request']
        response = post('/chat/read/decision', request_id=ticket['id'], approved=True)
        assert response.status_code == 200, response.json
        assert sent[-1].startswith('Результат чтения:\n') and goal not in sent[-1]
        feedback = json.loads(sent[-1].split('\n', 1)[1])[0]
        assert feedback['content'].strip() == (client[1]/'hero.gd').read_text('utf-8').splitlines()[line-1].strip()
        assert physical(client[1]) == before
    assert response.json['state'] == 'final' and len(sent) == 3
    assert sum(goal in message for message in sent) == 1


def test_rejected_step_never_starts_an_automatic_continuation(client, cold_tf6, monkeypatch):
    session, post, sent = conversation(client, cold_tf6, monkeypatch, [create('game.gd', 'extends Node\n')])
    before = physical(client[1])
    assert post('/chat', prompt='Сделай игру').json['pending_confirmation']
    result = post('/chat/confirm_action', approved=False)
    assert result.status_code == 200 and not result.json.get('continuation_request'), result.json
    assert physical(client[1]) == before and len(sent) == 1
    assert not session.task_text and session.continuation_ticket is None


def test_noop_proposal_does_not_complete_the_remaining_task(client, cold_tf6, monkeypatch):
    goal = 'Создай game.gd и player.gd.'
    noop = dict(action='patch_file', path='res://game.gd', search='extends Node', replace='extends Node')
    _, post, sent = conversation(client, cold_tf6, monkeypatch,
        [create('game.gd', 'extends Node\n'), noop, create('player.gd', 'extends Node\n')])
    assert post('/chat', prompt=goal).json['pending_confirmation']
    confirmed = post('/chat/confirm_action', approved=True)
    before = physical(client[1])
    response = advance(post, confirmed.json['continuation_request'])
    assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
    assert len(sent) == 3 and 'COMMITTED' in sent[1] and all(goal not in message for message in sent[1:])
    assert response.json['preview']['diffs'][0]['path'] == 'res://player.gd'
    assert physical(client[1]) == before


def test_repeated_noop_is_bounded_and_reports_incomplete_task(client, cold_tf6, monkeypatch):
    noop = dict(action='patch_file', path='res://hero.gd', search='extends Node', replace='extends Node')
    # Use an exact known substring, regardless of the fixture's native base.
    noop['search'] = noop['replace'] = (client[1]/'hero.gd').read_text('utf-8').splitlines()[0]
    _, post, sent = conversation(client, cold_tf6, monkeypatch, [noop, noop])
    before = physical(client[1]); response = post('/chat', prompt='Доделай всю игру.')
    assert response.status_code == 200 and response.json['state'] == 'final', response.json
    assert len(sent) == 2 and 'не завершена' in response.json['response']
    assert 'Доделай всю игру.' not in sent[-1]
    assert physical(client[1]) == before
