"""Preserve a real DONE/card frame across browser delivery, HTTP and write receipt."""
import json

import pytest

from .test_deepseek_delivery import _body, _install_composer
from .test_bug014_chat_turn import _setup_browser_chat
from .tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


@pytest.mark.parametrize('done_first', [False, True])
@pytest.mark.parametrize('summary_action', [False, True])
@pytest.mark.parametrize('active_task',[False,True],ids=['legacy-summary','active-continuation'])
def test_terminal_card_survives_confirm_and_summary(client, cold_tf6, monkeypatch, done_first, summary_action, active_task):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    gateway = app.extensions['godot_session'].gateway
    cid = app.extensions['native_references'].state.STATE['current_chat_id']
    before = physical(project)
    action = dict(action='create_file', path='res://receipt.gd', content='extends Node\n')
    mark = '[color=#888888]— агент предлагает действие (см. ниже) —[/color]'

    def answer(prompt):
        if 'Результат сервера после подтверждения' in prompt or 'Результат подтверждённого шага' in prompt:
            facts=json.loads(prompt.splitlines()[1] if active_task else prompt.splitlines()[-1])
            assert (facts[0] if active_task else facts)['state'] == 'COMMITTED'
            assert (project/'receipt.gd').read_bytes() == b'extends Node\n'
            return dict(text='Скрипт создан.\n===DONE===' + ('\n'+mark if summary_action else ''),
                        actionRaw=json.dumps(action) if summary_action else None)
        if 'Предложенное изменение уже соответствует' in prompt:
            return dict(text='Скрипт создан.\n===DONE===',actionRaw=None)
        text = 'Создам скрипт.\n' + ('===DONE===\n'+mark if done_first else mark+'\n===DONE===')
        return dict(text=text, actionRaw=json.dumps(action))

    composer = _install_composer(app, monkeypatch, 'route', answer)
    replies = []
    send = gateway.send

    def observe(*a, **kw):
        reply = send(*a, **kw)
        replies.append(reply)
        return reply

    monkeypatch.setattr(gateway, 'send', observe)

    def post(path, **fields):
        response = http.post(path, json=_body(app, state, **fields), headers=headers)
        assert response.status_code == 200, response.json
        return response.json

    proposal = post('/chat', chat_id=cid, prompt='создай скрипт')
    assert proposal['pending_confirmation'] and physical(project) == before
    assert replies[0]['done'] and replies[0]['finish_reason'] == 'stop'
    assert replies[0]['text'] == 'Создам скрипт.'
    assert replies[0]['raw'].endswith('```\n===DONE===')
    plan = proposal['preview']
    if not active_task:app.extensions['godot_session'].clear_task()
    receipt = post('/chat/confirm', approved=True, plan_id=plan['plan_id'], digest=plan['digest'])
    assert receipt['state'] == 'COMMITTED'
    ticket=receipt['continuation_request' if active_task else 'report_request']
    if active_task:ticket=dict(ticket,turn_id='1'*32)
    result = post('/chat/continue' if active_task else '/chat/report', **ticket)
    assert not result.get('pending_confirmation') and not result.get('read_request')
    assert len(composer.submits) == (3 if active_task and summary_action else 2)
    assert (result.get('answer') == ('Изменения применены. Ответ модели содержал запрос на дополнительное '
            'действие, поэтому этот шаг не выполнялся. Если нужно продолжить, отправьте новое сообщение — '
            'агент обработает его через обычный предпросмотр и подтверждение.') if summary_action and not active_task
            else result.get('answer') == 'Скрипт создан.')
    record = json.loads((state/'agent_turn_timings.json').read_text('utf-8'))[-1]
    assert (project/'receipt.gd').read_bytes()==b'extends Node\n'
    if active_task:
        assert record['kind']!='write_report'
        assert all('создай скрипт' not in prompt for prompt in composer.submits[1:])
    else:
        assert record['kind'] == 'write_report'
        assert record['summary_result'] == ('action_rejected' if summary_action else 'ok')
    assert post('/chat/rollback', plan_id=receipt['plan_id'], entry_id=receipt['entry_id'])['state'] == 'ROLLED_BACK'
    assert physical(project) == before


def test_terminal_card_without_a_marker_does_not_invent_done(client, cold_tf6, monkeypatch):
    _, _, _, _, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    from python.substrate.llm.parsers import parser_base
    from python.substrate.llm.parsers.panel_frame import classify
    from types import SimpleNamespace
    action = dict(action='list_files')
    text = 'Посмотрю файлы.\n[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
    frame = dict(text=text, actionRaw=json.dumps(action))
    raw, visible, actual, error, literal = classify('deepseek', SimpleNamespace(accepted_frame=frame),
                                                  text, text, action, parser_base)
    assert actual == action and not error and not literal
    assert not parser_base._has_done_marker(raw) and '===DONE===' not in visible


def test_card_followed_by_commentary_requests_a_corrected_terminal_action(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    cid = app.extensions['native_references'].state.STATE['current_chat_id']
    before = physical(project)
    action = dict(action='create_file', path='res://mini_game.gd', content='extends Node\n')
    mark = '[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
    attempts = []

    def answer(prompt):
        attempts.append(prompt)
        if len(attempts) == 1:
            # A dedicated DOM action is present, but explanatory text after its
            # card means it is not a terminal protocol block. It must be retried,
            # never silently downgraded to a completed prose answer.
            return dict(text='Начну со скрипта.\n'+mark+'\nСоздам сцену после твоего подтверждения.\n===DONE===',
                        actionRaw=json.dumps(action, ensure_ascii=False))
        return dict(text='Исправленный конечный вариант.\n'+mark+'\n===DONE===',
                    actionRaw=json.dumps(action, ensure_ascii=False))

    composer = _install_composer(app, monkeypatch, 'route', answer)

    def post(path, **fields):
        response = http.post(path, json=_body(app, state, **fields), headers=headers)
        assert response.status_code == 200, response.json
        return response.json

    proposal = post('/chat', chat_id=cid, prompt='Создай мини-игру и сначала предложи скрипт.')
    assert proposal.get('pending_confirmation'), proposal
    assert len(attempts) == len(composer.submits) == 2
    assert 'Границы команды' in composer.submits[1]
    assert physical(project) == before
    assert proposal['preview'] and proposal['preview']['plan_id']


def test_reference_body_after_dom_card_is_not_silently_discarded(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    cid = app.extensions['native_references'].state.STATE['current_chat_id']
    before = physical(project)
    mark = '[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
    action = dict(action='create_file', path='res://mini_game.gd', content='extends Node\n')
    attempts = []

    def answer(prompt):
        attempts.append(prompt)
        if len(attempts) == 1:
            # The native parser sees only the dedicated JSON card. Its reference
            # body is outside that card, as in the failed manual proposal, so it
            # returns a parse error rather than a resolved action dictionary.
            original = dict(action='create_file', path=action['path'],
                            content_ref='SCRIPT', content_ref_lines=63)
            return dict(text='Предлагаю скрипт.\nagent_actionКопироватьСкачать\n'+mark+
                        '\n===SCRIPT===\nextends Node\n===END_SCRIPT===\n'+
                        'Сцену создам после подтверждения.\n===DONE===',
                        actionRaw=json.dumps(original, ensure_ascii=False))
        return dict(text='Исправленный скрипт.\n'+mark+'\n===DONE===',
                    actionRaw=json.dumps(action))

    composer = _install_composer(app, monkeypatch, 'route', answer)
    response = http.post('/chat', json=_body(app, state, chat_id=cid,
        prompt='Предложи создание скрипта мини-игры.'), headers=headers)
    assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
    assert len(attempts) == len(composer.submits) == 2
    assert 'Границы команды' in composer.submits[1]
    assert physical(project) == before
    assert app.extensions['godot_session'].pending is not None
