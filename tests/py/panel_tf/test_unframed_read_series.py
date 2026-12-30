"""Several unlabelled JSON lines are one intent, but every read keeps its own consent."""
import json
import re

from tests.py.panel_tf.test_bug014_chat_turn import _setup_browser_chat
from tests.py.panel_tf.test_deepseek_delivery import _body, _install_composer
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


class _Driver:
    def __init__(self, text):
        self.text = text

    def execute_script(self, _script, text):
        return text == self.text


def test_two_unlabelled_json_lines_are_candidates_but_not_one_action():
    from python.substrate.assistant.native_bindings import NativeBindings
    NativeBindings().register()
    from python.substrate.llm.parsers.deepseek_plain_query import candidate, candidates

    text = '{"action":"list_files","max_depth":2}\n{"action":"list_scene"}'
    frame = {'text': text, 'actionRaw': None}
    assert candidates(_Driver(text), frame) == [
        {'action': 'list_files', 'max_depth': 2},
        {'action': 'list_scene'},
    ]
    assert candidate(_Driver(text), frame) is None
    assert candidates(_Driver('quoted'), frame) == []


def test_two_unframed_reads_are_confirmed_once_and_approved_separately(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    chat = app.extensions['native_references'].state.STATE['current_chat_id']
    (project / 'fixture.gd').write_text('# fixture\n', encoding='utf-8')
    scene = 'res://main.tscn'
    (project / 'main.tscn').write_text(
        '[gd_scene load_steps=2 format=3]\n\n[node name="Main" type="Node"]\n', encoding='utf-8')
    first = {'action': 'list_files', 'max_depth': 2}
    second = {'action': 'list_scene'}
    raw = '\n'.join(json.dumps(action) for action in (first, second))
    prompts = []

    def answer(prompt):
        prompts.append(prompt)
        if prompt.endswith('проверь проект'):
            return {'text': raw, 'actionRaw': None}
        if match := re.search(r'^AGENT_READ [a-f0-9]{16}$', prompt, re.M):
            return {'text': match[0], 'actionRaw': None}
        assert 'Результат чтения' in prompt
        return {'text': 'Готово.\n===DONE===', 'actionRaw': None}

    composer = _install_composer(app, monkeypatch, 'route', answer)
    composer.displayed_plain_text = raw
    before = physical(project)
    editor = {'schema_version': 1, 'scene': {'active': scene}}

    def post(route, **body):
        extra = {'editor_context': editor} if route == '/chat' else {}
        response = http.post(route, headers=headers,
                             json=_body(app, state, chat_id=chat, **extra, **body))
        assert response.status_code == 200, response.json
        return response.json

    result = post('/chat', prompt='проверь проект')
    ticket = result['read_request']
    assert ticket['action'] == first
    assert len(composer.submits) == 2
    assert all('fixture.gd' not in prompt and 'Main' not in prompt for prompt in composer.submits)

    result = post('/chat/read/decision', request_id=ticket['id'], approved=True)
    ticket = result['read_request']
    assert ticket['action'] == dict(second, path=scene)
    assert len(composer.submits) == 2  # The next consent is offered without another model turn.

    result = post('/chat/read/decision', request_id=ticket['id'], approved=True)
    assert result['state'] == 'final' and result['response'] == 'Готово.'
    assert len(composer.submits) == 3
    combined = composer.submits[-1]
    assert 'fixture.gd' in combined and 'Main' in combined
    assert physical(project) == before


def test_inline_code_prose_json_read_requires_intent_then_read_consent(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    chat = app.extensions['native_references'].state.STATE['current_chat_id']
    action = {'action':'read_file','paths':['res://project.godot','res://src/mini_game.gd'],'max_chars':4000}
    json_line=json.dumps(action,separators=(',',':'),ensure_ascii=False)
    rendered=('В проекте уже есть [code]src/scenes/main.tscn[/code] и [code]src/mini_game.gd[/code] — '
              'посмотрю их, чтобы не дублировать.\n'+json_line+'\n===DONE===')
    stream=('В проекте уже есть src/scenes/main.tscn и src/mini_game.gd — посмотрю их, чтобы не дублировать.\n'
            +json_line+'\n===DONE===')
    confirmations=[]

    def answer(prompt):
        if marker := re.search(r'^AGENT_READ [a-f0-9]{16}$', prompt, re.M):
            confirmations.append(marker[0])
            return {'text':marker[0]+'\n===DONE===','actionRaw':None}
        assert prompt.endswith('сделай маленькую игру со сценой и скриптом')
        return {'text':rendered,'actionRaw':None}

    composer=_install_composer(app,monkeypatch,'route',answer)
    composer.displayed_plain_text=rendered
    from python.substrate.llm.parsers.deepseek_parser import DeepSeekParser
    monkeypatch.setattr(DeepSeekParser,'answer_stream',
                        lambda self,driver: (confirmations[-1]+'\n===DONE===') if confirmations else stream)
    driver=app.extensions['godot_session'].gateway.current_driver()
    from python.substrate.llm.parsers.deepseek_plain_query import _TERMINAL_JSON_PARAGRAPHS
    execute=composer.execute_script
    def execute_with_dom_candidate(script,*args):
        if script==_TERMINAL_JSON_PARAGRAPHS:
            return [json_line]
        return execute(script,*args)
    monkeypatch.setattr(composer,'execute_script',execute_with_dom_candidate)

    (project/'src').mkdir(exist_ok=True)
    (project/'src/mini_game.gd').write_text('extends Node\n',encoding='utf-8')
    before=physical(project)
    body=_body(app,state,chat_id=chat,prompt='сделай маленькую игру со сценой и скриптом')
    result=http.post('/chat',headers=headers,json=body)
    assert result.status_code==200,result.get_json()
    ticket=result.json['read_request']
    assert ticket['action']==action
    assert len(confirmations)==1 and len(composer.submits)==2
    assert result.json['state']=='pending_read'
    assert physical(project)==before


def test_missing_active_scene_does_not_hide_the_first_read(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    chat = app.extensions['native_references'].state.STATE['current_chat_id']
    (project / 'fixture.gd').write_text('# fixture\n', encoding='utf-8')
    raw = '{"action":"list_files"}\n{"action":"list_scene"}'

    def answer(prompt):
        if prompt.endswith('проверь проект'):
            return {'text': raw, 'actionRaw': None}
        if match := re.search(r'^AGENT_READ [a-f0-9]{16}$', prompt, re.M):
            return {'text': match[0], 'actionRaw': None}
        assert 'fixture.gd' in prompt and 'Нет сохранённой активной сцены' in prompt
        return {'text': 'Нужен путь к сцене.\n===DONE===', 'actionRaw': None}

    composer = _install_composer(app, monkeypatch, 'route', answer)
    composer.displayed_plain_text = raw
    body = _body(app, state, chat_id=chat, prompt='проверь проект')
    ticket = http.post('/chat', headers=headers, json=body).json['read_request']
    assert ticket['action'] == {'action': 'list_files'}
    result = http.post('/chat/read/decision', headers=headers,
                       json=_body(app, state, chat_id=chat, request_id=ticket['id'], approved=True))
    assert result.status_code == 200 and result.json['state'] == 'final'
    assert 'read_request' not in result.json
    assert result.json['response'] == 'Нужен путь к сцене.'
    assert len(composer.submits) == 3


def test_denying_the_first_read_drops_the_rest_of_the_series(client, cold_tf6, monkeypatch):
    http, headers, state, project, app = _setup_browser_chat(client, cold_tf6, monkeypatch)
    chat = app.extensions['native_references'].state.STATE['current_chat_id']
    raw = '{"action":"list_files"}\n{"action":"list_files","max_depth":1}'

    def answer(prompt):
        if prompt.endswith('проверь проект'):
            return {'text': raw, 'actionRaw': None}
        if match := re.search(r'^AGENT_READ [a-f0-9]{16}$', prompt, re.M):
            return {'text': match[0], 'actionRaw': None}
        raise AssertionError('denied series must not reach the model again')

    composer = _install_composer(app, monkeypatch, 'route', answer)
    composer.displayed_plain_text = raw
    session = app.extensions['godot_session']
    body = _body(app, state, chat_id=chat, prompt='проверь проект')
    ticket = http.post('/chat', headers=headers, json=body).json['read_request']
    assert session.gateway.read_batch is not None
    denied = http.post('/chat/read/decision', headers=headers,
                       json=_body(app, state, chat_id=chat, request_id=ticket['id'], approved=False))
    assert denied.status_code == 200 and denied.json['state'] == 'final'
    assert session.gateway.read_batch is None
    assert len(composer.submits) == 2


def test_repeated_first_read_cannot_attach_its_queue_to_another_request(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from python.modules.assistant.write.operations import turn

    previous = {'action': 'list_files'}
    second = {'action': 'list_scene', 'path': 'res://other.tscn'}
    current = {'action': 'list_files', 'max_depth': 3}

    def reply(prompt, **kwargs):
        if prompt == 'result':
            return {'unframed_candidates': [previous, second]}
        if match := re.search(r'^AGENT_READ [a-f0-9]{16}$', prompt, re.M):
            return {'text': match[0], 'raw': match[0], 'done': True}
        assert 'уже отправлен' in prompt
        return {'action': current}

    monkeypatch.setattr(turn, 'system_prompt', lambda *args, **kw: '')
    monkeypatch.setattr(turn, 'checked_read', lambda registry, action: action)
    monkeypatch.setattr(turn, 'read_feedback', lambda *args: 'result')
    gateway = SimpleNamespace(approved_read=SimpleNamespace(get=lambda: previous), send=reply, queue_reads=Mock())
    ctx = SimpleNamespace(port=lambda _: gateway, registry={})
    reply = turn.call({'text': 'read'}, ctx)
    assert reply['state'] == 'pending_read' and reply['action'] == current and reply['turns_used'] == 3
    gateway.queue_reads.assert_not_called()


def test_scene_read_uses_explicit_nested_path_and_keeps_denial_fatal(monkeypatch):
    from types import SimpleNamespace
    import pytest
    from python.kernel.errors import AppError
    from python.modules.assistant.write.operations import turn

    monkeypatch.setattr(turn, 'system_prompt', lambda *a, **kw: '')
    request = {'action': 'list_scene', 'arguments': {'scene': 'res://explicit.tscn'}}
    gateway = SimpleNamespace(approved_read=SimpleNamespace(get=lambda: None),
                              active_scene_path=lambda: pytest.fail('explicit path ignored'),
                              send=lambda *a, **kw: {'action': request})
    ctx = SimpleNamespace(port=lambda _: gateway, registry={})
    with pytest.raises(AppError) as denied:
        turn.call({'text': 'scene'}, ctx)
    assert denied.value.kind == 'denied'
    gateway.send = lambda *a, **kw: {'action': {'action': 'list_scene'}}
    gateway.active_scene_path = lambda: None
    reply = turn.call({'text': 'scene'}, ctx)
    assert reply['state'] == 'final' and 'Нет сохранённой активной сцены' in reply['text']
    assert reply['action'] is None and reply['turns_used'] == 1
