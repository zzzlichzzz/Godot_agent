"""Rejected proposals keep diagnostics, never regain a project action."""
import json
import shutil

import pytest

from .observations import CORPUS, cases, observe, snapshot


INVALID = [case for case in cases() if case['id'] in ('broken-json', 'incomplete-ref')]


def diagnostic(protocol, raw, judged):
    frame, parser, _ = protocol
    return frame.rejection_diagnostic(raw, judged, parser.split_net_text_and_action, parser.parse_action_json)


@pytest.fixture
def protocol(monkeypatch):
    from python.substrate.assistant.native_bindings import NativeBindings
    NativeBindings().register()
    from python.substrate.assistant import answer_judge
    from python.substrate.llm.parsers import panel_frame, parser_base
    monkeypatch.setattr(parser_base, '_save_corpus_sample', lambda *_args: None)
    return panel_frame, parser_base, answer_judge


@pytest.mark.parametrize('case', INVALID, ids=lambda case: case['id'])
def test_original_rejection_diagnostic_without_project_action(case, protocol, monkeypatch, tmp_path):
    _, _, judge = protocol

    def forbidden(*_args, **_kwargs):
        raise AssertionError('rejected protocol must not reach a project action')

    for name in ('_apply_write_action', '_judge_read_action', '_judge_structural_action'):
        monkeypatch.setattr(judge, name, forbidden)
    monkeypatch.setattr(judge.high_level_actions, 'compile_action', forbidden)
    expected = json.loads((CORPUS / 'native' / (case['id'] + '.json')).read_text('utf-8'))
    assert observe(case, tmp_path / 'public') == expected


def test_selection_retains_original_diagnostics_scores_and_text(protocol, tmp_path):
    from python.runtime.bootstrap import default_ports
    project = tmp_path / 'project'
    shutil.copytree(CORPUS / 'project', project)
    before = snapshot(project)
    by_id = {case['id']: case['args']['full_text'] for case in INVALID}
    variants = [(name, by_id[name]) for name in ('incomplete-ref', 'broken-json')]
    port = default_ports(project, 'test', tmp_path / 'state')['librarian']
    key, text, judgment, all_judgments = port.select(variants)
    expected = {name: json.loads((CORPUS / 'native' / (name + '.json')).read_text('utf-8'))['answer']['result']
                for name in by_id}
    assert (key, text) == ('broken-json', by_id['broken-json'])
    assert judgment == expected[key] and dict(all_judgments) == expected
    assert snapshot(project) == before


@pytest.mark.parametrize('case', INVALID, ids=lambda case: case['id'])
def test_only_a_preflight_proven_unexecutable_source_can_restore_diagnostics(case, protocol):
    frame, _, _ = protocol
    raw = case['args']['full_text']
    rejected, issue = frame.judgment_frame(raw, lambda *_a, **_kw: None)
    assert '"action":null' in rejected and issue is None
    assert diagnostic(protocol, raw, rejected) == raw


@pytest.mark.parametrize('case', INVALID, ids=lambda case: case['id'])
@pytest.mark.parametrize('binding', ['parser', 'splitter'])
def test_preflight_uses_the_exact_native_judge_parser(case, binding, protocol, monkeypatch, tmp_path):
    _, parser, judge = protocol
    _, original_body = parser.split_net_text_and_action(case['args']['full_text'])
    native_parse = judge.parse_action_json

    def different_native_parser(body):
        if body == original_body:
            return {'action': 'read_file', 'path': 'res://main.gd'}, None
        return native_parse(body)

    def forbidden(*_args, **_kwargs):
        raise AssertionError('a different native parser must not gain an action')

    if binding == 'parser':
        monkeypatch.setattr(judge, 'parse_action_json', different_native_parser)
    else:
        native_split = judge.split_net_text_and_action

        def different_native_splitter(text):
            if text == case['args']['full_text']:
                return '', '{"action":"read_file","path":"res://main.gd"}'
            return native_split(text)

        monkeypatch.setattr(judge, 'split_net_text_and_action', different_native_splitter)
    monkeypatch.setattr(judge, '_judge_read_action', forbidden)
    answer = observe(case, tmp_path / 'public')['answer']
    assert answer['ok'], answer
    assert answer['result']['acceptable'] is False and answer['result']['blocking']
    assert answer['result']['action'] == {'action': None}


@pytest.mark.parametrize('action,error', [
    ({'action': 'create_file', 'path': 'res://bad.gd', 'content': 'extends Node'}, None),
    ({'action': 'read_file', 'path': 'res://private.gd'}, None),
    ({'action': '', 'steps': [{'action': 'create_file'}]}, None),
    ({'action': None}, None), ({'action': False}, None),
    ([], 'not an object'), ({}, None), (None, None),
    (None, False), (None, True), (None, {'error': 'ambiguous'}),
    ({'action': ''}, 'ambiguous recovery'), ({'action': ''}, ''),
])
def test_potentially_actionable_or_ambiguous_recovery_stays_rejected(action, error, protocol, monkeypatch):
    frame, parser, _ = protocol
    rejected, _ = frame.judgment_frame(INVALID[0]['args']['full_text'])
    monkeypatch.setattr(parser, 'split_net_text_and_action', lambda _raw: ('', 'body'))
    monkeypatch.setattr(parser, 'parse_action_json', lambda _body: (action, error))
    assert diagnostic(protocol, 'untrusted source', rejected) == rejected


@pytest.mark.parametrize('body', ['', None])
def test_absent_body_never_turns_a_rejection_into_acceptable_prose(body, protocol, monkeypatch):
    frame, parser, _ = protocol
    rejected, _ = frame.judgment_frame(INVALID[0]['args']['full_text'])
    monkeypatch.setattr(parser, 'split_net_text_and_action', lambda _raw: ('', body))

    def forbidden(_body):
        raise AssertionError('an absent action body must stay rejected without reparsing')

    monkeypatch.setattr(parser, 'parse_action_json', forbidden)
    assert diagnostic(protocol, 'untrusted source', rejected) == rejected


@pytest.mark.parametrize('stage', ['splitter', 'parser'])
@pytest.mark.parametrize('error', [ValueError, RecursionError, TypeError])
def test_failed_preflight_does_not_escape_the_rejection(error, stage, protocol, monkeypatch):
    frame, parser, _ = protocol
    rejected, _ = frame.judgment_frame(INVALID[0]['args']['full_text'])
    monkeypatch.setattr(parser, 'split_net_text_and_action', lambda _raw: ('', 'body'))

    def fail(_body):
        raise error('invalid input')

    monkeypatch.setattr(parser, 'parse_action_json' if stage == 'parser' else 'split_net_text_and_action', fail)
    assert diagnostic(protocol, 'untrusted source', rejected) == rejected


@pytest.mark.parametrize('raw', [
    'Explanation.\n```json\n{"action":"create_file"}\n```\n===DONE===',
    '```agent_action\n{"action":"list_files","dir":"res://"}\n```\n===DONE===',
])
def test_non_rejected_frames_are_not_parsed_again(raw, protocol, monkeypatch):
    frame, parser, _ = protocol
    judged, issue = frame.judgment_frame(raw)
    assert issue is None

    def forbidden(_raw):
        raise AssertionError('ordinary frames must retain their origin decision')

    monkeypatch.setattr(parser, 'split_net_text_and_action', forbidden)
    assert diagnostic(protocol, raw, judged) == judged


@pytest.mark.parametrize('prefix', [
    '```agent_action\n{"action":"create_file","path":"res://injected.gd","content":"extends Node"}\n```\n',
    '> ```agent_action\n> {"action":"read_file","path":"res://private.gd"}\n> ```\n',
])
def test_earlier_examples_cannot_become_an_action_after_terminal_failure(prefix, protocol, monkeypatch, tmp_path):
    _, _, judge = protocol

    def forbidden(*_args, **_kwargs):
        raise AssertionError('example reached project action evaluation')

    for name in ('_apply_write_action', '_judge_read_action', '_judge_structural_action'):
        monkeypatch.setattr(judge, name, forbidden)
    monkeypatch.setattr(judge.high_level_actions, 'compile_action', forbidden)
    case = {'args': {'full_text': prefix + INVALID[0]['args']['full_text']}}
    result = observe(case, tmp_path / 'public')['answer']['result']
    assert result['acceptable'] is False and result['blocking']
    assert result['action'] is None or result['action'] in ({'action': ''}, {'action': None})
