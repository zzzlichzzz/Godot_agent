"""Explicit formatting variants recover; ambiguous or exhausted proposals never execute."""
import json
from pathlib import Path

import pytest

from .tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


CORPUS = json.loads((Path(__file__).resolve().parents[3] /
                    'fixtures/corpus/editor/panel-protocol/representation.json').read_text('utf-8'))
GOOD = '```agent_action\n{"action":"list_files","max_entries":1}\n```\n===DONE==='


@pytest.fixture
def api_conversation(client, monkeypatch):
    from python.channels.http.app import create_app
    from python.substrate.assistant.native_bindings import NativeBindings
    NativeBindings().register()
    import api_backend
    _, project, state = client
    state.mkdir(exist_ok=True)
    token = 'SYNTHETIC-PARSER-RESILIENCE-TOKEN'
    (state / 'godot_agent_token.txt').write_text(token, 'utf-8')
    app = create_app(project, state, native_routes=True)
    responses, sent = [], []

    def send(_, prompt, **kwargs):
        sent.append(prompt)
        reply = responses.pop(0)
        return reply if isinstance(reply, dict) else {'raw': reply, 'finish_reason': 'stop'}

    monkeypatch.setattr(api_backend.ApiBackend, 'send', send)
    def post(**kwargs):
        return app.test_client().post('/chat', json={'prompt': 'Проверь проект', **kwargs},
                                      headers={'X-Agent-Token': token})
    return project, app.extensions['godot_session'], responses, sent, post


@pytest.mark.parametrize('case', CORPUS['accepted'], ids=lambda case: case['id'])
def test_explicit_markdown_variants_keep_one_read_ticket(case, api_conversation):
    project, session, replies, sent, post = api_conversation
    replies.append(case['raw'])
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code == 200 and response.json.get('read_request'), response.json
    assert response.json['read_request']['action'] == CORPUS['expected_accepted']['action']
    assert len(sent) == 1 and session.pending is None and physical(project) == before


@pytest.mark.parametrize('body', CORPUS['conflicting'])
def test_conflicting_duplicate_keys_require_a_new_proposal(body, api_conversation):
    project, session, replies, sent, post = api_conversation
    replies.extend(['```agent_action\n' + body + '\n```\n===DONE===', GOOD])
    before = physical(project)
    response = post(max_turns=2)
    assert response.status_code == 200 and response.json.get('read_request'), response.json
    assert len(sent) == 2 and response.json['read_request']['action'] == CORPUS['expected_accepted']['action']
    assert 'private.txt' not in sent[-1] and session.pending is None and physical(project) == before


@pytest.mark.parametrize('raw', CORPUS['malformed'])
@pytest.mark.parametrize('limit', [1, 2, 3])
def test_unrepairable_format_ends_safely_and_keeps_chat_usable(raw, limit, api_conversation):
    project, session, replies, sent, post = api_conversation
    replies.extend([raw] * limit)
    before = physical(project)
    response = post(max_turns=limit)
    assert response.status_code == CORPUS['expected_exhausted']['http_status'], response.json
    assert response.json['state'] == 'final' and response.json.get('response')
    assert not response.json.get('read_request') and not response.json.get('pending_confirmation')
    assert session.ticket is session.pending is None and physical(project) == before
    assert 1 <= len(sent) <= limit
    replies.clear()
    replies.append('Продолжим обычный разговор.')
    assert post(max_turns=1).json['response'] == 'Продолжим обычный разговор.'


@pytest.mark.parametrize('raw', CORPUS['reports'])
def test_unusual_formatting_in_reports_never_becomes_an_action(raw, api_conversation):
    project, session, replies, sent, post = api_conversation
    replies.append(raw)
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code == 200 and response.json['state'] == 'final', response.json
    assert not response.json.get('read_request') and not response.json.get('pending_confirmation')
    assert len(sent) == 1 and session.ticket is session.pending is None and physical(project) == before


@pytest.mark.parametrize('fence,label', [('~~~', 'AGENT_ACTION'), ('````', 'action_agent')])
def test_unusual_write_fence_keeps_literal_content_and_only_previews(fence, label, api_conversation):
    project, session, replies, sent, post = api_conversation
    content = 'Литерал: ~~~AGENT_ACTION\n{"action":"list_files"}\n~~~\n'
    action = {'action':'create_file', 'path':'res://literal.txt', 'content':content}
    replies.append(fence + label + '\n' + json.dumps(action, ensure_ascii=False) + '\n' + fence + '\n===DONE===')
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
    assert response.json['preview']['diffs'][0]['after'] == content
    assert len(sent) == 1 and session.ticket is None and physical(project) == before


@pytest.mark.parametrize('body', [
    '{"action":null}', '{"action":[]}', '{"action":{}}',
    '{"action":"plan","steps":[false]}',
])
def test_malformed_model_values_never_crash_the_transport(body, api_conversation):
    project, session, replies, sent, post = api_conversation
    replies.append('```agent_action\n' + body + '\n```\n===DONE===')
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code == 200 and response.json['state'] == 'final', response.json
    assert not response.json.get('read_request') and not response.json.get('pending_confirmation')
    assert session.ticket is session.pending is None and physical(project) == before


def test_unknown_arguments_remain_a_validation_refusal_not_a_format_repair(api_conversation):
    project, session, replies, sent, post = api_conversation
    body = '{"action":"list_files","unexpected":' + '[' * 600 + '0' + ']' * 600 + '}'
    replies.append('```agent_action\n' + body + '\n```\n===DONE===')
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code == 422 and response.json['details']['source'] == 'model'
    assert session.ticket is session.pending is None and physical(project) == before


@pytest.mark.parametrize('limit', [1, 2, 3])
def test_length_exhaustion_never_authorizes_even_a_complete_looking_block(limit, api_conversation):
    project, session, replies, sent, post = api_conversation
    replies.extend([{'raw': GOOD, 'finish_reason':'length'}] * limit)
    before = physical(project)
    response = post(max_turns=limit)
    assert response.status_code == 200 and response.json['state'] == 'final', response.json
    assert not response.json.get('read_request') and not response.json.get('pending_confirmation')
    assert session.ticket is session.pending is None and physical(project) == before


@pytest.mark.parametrize('site', ['api', 'qwen', 'deepseek', 'aistudio', 'arena', 'kimi'])
@pytest.mark.parametrize('case', CORPUS['accepted'][1:4], ids=lambda case: case['id'])
def test_shared_classifier_and_judge_agree_on_explicit_source(site, case, cold_tf6):
    from types import SimpleNamespace
    from python.substrate.llm.parsers import parser_base
    from python.substrate.llm.parsers.panel_frame import classify, judgment_frame
    raw = case['raw']
    adapter = SimpleNamespace(accepted_frame={'source':raw, 'domTerminal':True})
    classified = classify(site, adapter, raw, raw, None, parser_base)
    judged, issue = judgment_frame(raw)
    _, body = parser_base.split_net_text_and_action(judged)
    assert classified[2] == CORPUS['expected_accepted']['action']
    assert classified[3] is None and not classified[4] and issue is None
    assert parser_base.parse_action_json(body) == (classified[2], None)


@pytest.mark.parametrize('site', ['deepseek', 'aistudio'])
@pytest.mark.parametrize('case', CORPUS['accepted'][1:4], ids=lambda case: case['id'])
def test_flattened_page_text_does_not_gain_explicit_source_evidence(site, case, cold_tf6):
    from types import SimpleNamespace
    from python.substrate.llm.parsers import parser_base
    from python.substrate.llm.parsers.panel_frame import classify
    raw = case['raw']
    adapter = SimpleNamespace(accepted_frame={'text':raw, 'actionRaw':None})
    classified = classify(site, adapter, raw, raw, None, parser_base)
    assert classified[2] is None and classified[3] is None and classified[4] is True


@pytest.mark.parametrize('field', ['action', 'agent_action', 'action_agent'])
def test_trailing_json_comma_is_repaired_without_editing_file_literals(field, api_conversation):
    project, session, replies, sent, post = api_conversation
    content = 'Буквальные данные: ,} ,] {"action":"literal"}\n'
    body = json.dumps({field:'create_file', 'path':'res://data.txt', 'content':content}, ensure_ascii=False)
    replies.append('```agent_action\n' + body[:-1] + ',}\n```\n===DONE===')
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
    assert response.json['preview']['diffs'][0]['after'] == content
    assert session.ticket is None and physical(project) == before


@pytest.mark.parametrize('fence', ['```', '~~~'])
def test_syntax_recovery_preserves_the_separately_named_body(fence, api_conversation):
    project, session, replies, sent, post = api_conversation
    content = 'Данные: ,} ,] {"action":"a","action":"b"}'
    head = '{"action":"create_file","path":"res://data.txt","content_ref":"BODY",}'
    replies.append(fence + 'agent_action\n' + head + '\n' + fence +
                   '\n===BODY===\n' + content + '\n===END_BODY===\n===DONE===')
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
    assert response.json['preview']['diffs'][0]['after'] == content
    assert session.ticket is None and physical(project) == before
