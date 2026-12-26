"""A simulated provider receives a gameplay reference only after read consent."""
import json
from importlib import import_module

import pytest

from tests.py.panel_tf.test_bug014_chat_turn import _setup_browser_chat
from tests.py.panel_tf.test_control_envelope import panel_body
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


@pytest.mark.parametrize('approve', [False, True])
@pytest.mark.parametrize('language', ['gd', 'cs'])
def test_panel_asks_before_returning_gameplay_evidence(client, cold_tf6, monkeypatch, approve, language):
    http, headers, state, root, app = _setup_browser_chat(client, cold_tf6, monkeypatch, 'aistudio')
    cid = app.extensions['native_references'].state.STATE['current_chat_id']
    if language == 'gd':
        (root / 'ladder.gd').write_text('func ascendLadder():\n    velocity.y = 4\n', encoding='utf-8')
        symbol, evidence = 'ascendLadder', 'L2: velocity.y = 4'
    else:
        (root / 'ladder.cs').write_text('class Motor { void AscendLadder(){\n    Velocity = Vector3.Up;\n} }')
        symbol, evidence = 'AscendLadder', 'L2: Velocity = Vector3.Up;'
    before = physical(root)
    sent = []
    request = dict(action='ask_librarian', query='Как герой взбирается по стремянке?', budget_chars=500)

    def send(_, prompt, **kw):
        sent.append(prompt)
        return dict(text='Проверка.', action=request if len(sent) == 1 else None)

    monkeypatch.setattr(import_module('python.substrate.llm.browser.backends.browser_backend').BrowserBackend, 'send', send)

    def post(route, **kw):
        body = dict(panel_body(app, state, chat_id=cid, **kw), allow_addons=False, allow_self_edit=False)
        response = http.post(route, headers=headers, json=body)
        assert response.status_code == 200, response.json
        return response.json

    ticket = post('/chat', prompt='Найди механику подъёма')['read_request']
    assert len(sent) == 1 and symbol not in sent[0] and evidence not in sent[0]
    assert post('/chat/read/decision', approved=approve, request_id=ticket['id'])['state'] == 'final'
    assert physical(root) == before
    if approve:
        result = json.loads(sent[1].split('\n')[1])[0]
        assert f'res://ladder.{language}:1 {symbol}' in result and evidence in result
    else:
        assert len(sent) == 1
