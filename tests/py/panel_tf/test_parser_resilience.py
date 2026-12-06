"""Explicit formatting variants recover; ambiguous or exhausted proposals never execute."""
import json
from pathlib import Path

import pytest

from .tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


CORPUS = json.loads((Path(__file__).resolve().parents[3] /
                    'fixtures/corpus/editor/panel-protocol/representation.json').read_text('utf-8'))
GOOD = '```agent_action\n{"action":"list_files","max_entries":1}\n```\n===DONE==='
CONTINUED = 'Продолжим после ошибочного предложения.'


@pytest.mark.parametrize('content', ['\ud800', 'prefix \udfff suffix'])
def test_invalid_unicode_content_is_refused_without_killing_chat(content, api_conversation):
    project, session, replies, sent, post = api_conversation
    action = dict(action='create_file', path='res://unicode.txt', content=content)
    replies.append('```agent_action\n'+json.dumps(action)+'\n```\n===DONE===')
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code in (200, 422), response.json
    assert session.ticket is session.pending is None and physical(project) == before
    replies.append(CONTINUED)
    continued = post(max_turns=1)
    assert continued.status_code == 200 and continued.json['response'] == CONTINUED
    assert physical(project) == before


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


def test_effective_prompt_defines_task_completion_and_step_boundaries():
    from python.modules.assistant.shared.prompts import instructions

    prompt = ' '.join(instructions(None, True).split())
    assert 'DONE ends this response only' in prompt
    assert 'Continue the same task after an approved write or read' in prompt
    assert 'do not ask the user to repeat it' in prompt
    assert 'deterministic related text changes' in prompt
    assert "Wait for that write's separate preview and explicit approval" in prompt
    assert 'each read request also requires its own consent' in prompt
    assert 'only a matching COMMITTED receipt confirms a write' in prompt
    assert 'Do not wait for a separate user request to batch related scripts' in prompt
    assert 'A text-only plan remains one atomic text preview' in prompt
    assert 'one mixed plan' in prompt and 'without new model calls' in prompt
    assert 'Rejection, Stop or failure discards its tail' in prompt
    assert 'no nested plans, reads or renames' in prompt
    assert 'Create the required scripts first' in prompt
    assert '"op":"attach_script"' in prompt and '"op":"set_main_scene"' in prompt
    assert 'script-free' not in prompt
    assert 'all requested deliverables are confirmed complete' in prompt
    assert 'state that the task is incomplete' in prompt
    assert 'line-count estimate is not grounds to reject' in prompt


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


def test_mismatched_reference_line_count_does_not_discard_complete_body(api_conversation):
    project, session, replies, sent, post = api_conversation
    content = 'extends Node\n'
    action = {'action':'create_file', 'path':'res://mini_game.gd',
              'content_ref':'SCRIPT', 'content_ref_lines':3}
    damaged = ('```agent_action\n'+json.dumps(action)+'\n===SCRIPT===\n'+content+
               '===END_SCRIPT===\n```\n===DONE===')
    replies.append(damaged)
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code == 200 and response.json.get('pending_confirmation'), response.json
    assert len(sent) == 1
    assert response.json['preview']['diffs'][0]['after'] == content.rstrip('\n')
    assert session.ticket is None and physical(project) == before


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


@pytest.mark.parametrize('operations', [1, True, 1.5])
def test_atomic_operations_wrong_type_cannot_crash_or_poison_chat(operations, api_conversation):
    project, session, replies, sent, post = api_conversation
    body = {'action':'project_command', 'command':{'type':'atomic_files', 'operations':operations}}
    replies.append('```agent_action\n' + json.dumps(body) + '\n```\n===DONE===')
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code in (200, 422), response.json
    assert not response.json.get('read_request') and not response.json.get('pending_confirmation')
    assert session.ticket is session.pending is None and physical(project) == before
    replies.append(CONTINUED)
    response = post(max_turns=1)
    assert response.status_code == 200 and response.json['response'] == CONTINUED


@pytest.mark.parametrize('field,value', [('raw', {'bad':True}), ('raw', [GOOD]), ('raw', 7),
                                          ('text', {'bad':True}), ('text', [GOOD])])
def test_nontext_reply_cannot_authorize_or_crash_the_chat(field, value, api_conversation):
    project, session, replies, sent, post = api_conversation
    replies.append({field:value, 'finish_reason':'stop'})
    before = physical(project)
    response = post(max_turns=1)
    assert response.status_code == 200 and response.json['state'] == 'final', response.json
    assert session.ticket is session.pending is None and physical(project) == before
    replies.append(CONTINUED)
    assert post(max_turns=1).json['response'] == CONTINUED


@pytest.mark.parametrize('site', ['api', 'qwen', 'deepseek', 'aistudio', 'arena', 'kimi'])
def test_invalid_atomic_type_is_safe_in_shared_classifier_and_judge(site, cold_tf6):
    from types import SimpleNamespace
    from python.substrate.llm.parsers import parser_base
    from python.substrate.llm.parsers.panel_frame import classify, judgment_frame
    raw = '```agent_action\n{"action":"project_command","command":{"type":"atomic_files","operations":1}}\n```\n===DONE==='
    adapter = SimpleNamespace(accepted_frame={'source':raw, 'domTerminal':True})
    result = classify(site, adapter, raw, raw, None, parser_base)
    assert result[2] is None and result[3] and result[4] is False
    judged, issue = judgment_frame(raw, lambda *_a, **_kw: None)
    assert '"action":null' in judged and issue is None
