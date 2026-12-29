"""Exercise the full sender with an inert composer and deterministic clock."""
from unittest.mock import Mock

import pytest

from tests.py.browser.runtime_cases import Clock, references


@pytest.mark.parametrize('explicit', [True, False])
def test_text_action_fallback_respects_explicit_answer(explicit):
    with references() as modules:
        parser = modules['parser_base'].BaseSiteParser()
        parser.answer_stream = Mock(return_value='{"action":"search", "query":"needle"}')
        answer = {'text': 'response'}
        if explicit:
            answer['actionRaw'] = '{"action":"read", "path":"res://a.gd"}'
        result = parser._finish_answer(object(), answer)
        assert result['action']['action'] == ('read_file' if explicit else 'search')
        if explicit:
            assert result['action']['paths'] == ['res://a.gd']
        assert parser.answer_stream.call_count == int(not explicit)


@pytest.mark.parametrize('cancel', [True, False])
def test_wait_interrupt_does_not_return_previous_answer(monkeypatch, cancel):
    with references() as modules:
        base = modules['parser_base']
        clock = Clock()
        monkeypatch.setattr(base, 'time', clock)
        parser = base.BaseSiteParser()
        parser.count_answers = lambda driver: 1
        parser.is_generating = lambda driver: False
        parser.answer_stream = lambda driver: 'previous'
        with pytest.raises(base.ParserCancelled if cancel else TimeoutError):
            parser.wait_for_new_answer(object(), 1, baseline={'text': 'previous'}, timeout=1,
                                       poll_interval=.25, cancel_cb=lambda: cancel)
        assert clock.now == (0 if cancel else 1)


@pytest.mark.parametrize('outcome', ['partial', 'timeout', 'stale', 'cancel', 'unsent'])
def test_sender_observes_one_submission_and_bounded_regeneration(monkeypatch, outcome):
    with references() as modules:
        base = modules['parser_base']
        monkeypatch.setattr(base, 'time', Clock())
        parser = base.BaseSiteParser()
        parser.REGENERATE_RETRIES = 1
        parser.SEND_RETRIES = 0
        for name in ('_log', 'switch_to_site_window', '_maybe_harden_background_tab',
                     'insert_input', 'before_submit', 'after_submit', 'submit'):
            setattr(parser, name, Mock(return_value=None))
        driver = Mock()
        driver.execute_script.return_value = 'request'
        parser.insert_input_for_send = Mock(return_value='insert')
        parser.find_input = parser._wait_for_input = Mock(return_value=object())
        parser.is_generating = Mock(return_value=False)
        parser._read_input_text = Mock(return_value='request')
        parser._wait_field_matches = Mock(return_value=True)
        parser.confirm_sent = Mock(return_value=outcome != 'unsent')
        parser.count_answers = Mock(return_value=1)
        baseline = {'text': 'previous'}
        parser.extract_answer_snapshot = Mock(return_value=baseline)
        parser.extract_answer_robust = Mock(return_value=baseline)
        parser.try_regenerate = Mock(return_value=True)
        answer = {'text': 'complete\n===DONE==='}
        first = {'partial': {'text': 'unfinished', 'actionRaw': '{"action":'}, 'stale': {},
                 'cancel': base.ParserCancelled(), 'timeout': TimeoutError()}.get(outcome)
        parser.wait_for_new_answer = Mock(side_effect=[first, answer])
        if outcome == 'cancel':
            with pytest.raises(base.ParserCancelled):
                parser.send_message_and_get_response(driver, 'request')
        else:
            result = parser.send_message_and_get_response(driver, 'request')
            # Optional json_repair can produce an empty action name from a truncated value.
            if outcome == 'partial':
                assert not (result['action'] or {}).get('action')
            else:
                assert result['action'] is None
            if outcome in ('unsent', 'stale'):
                assert result['text'].startswith('[Ошибка]')
            else:
                assert result['text'] == ('complete' if outcome == 'timeout' else 'unfinished')
        assert parser.submit.call_count == 1
        assert parser.try_regenerate.call_count == int(outcome == 'timeout')
        assert parser.wait_for_new_answer.call_count == {'timeout': 2, 'unsent': 0}.get(outcome, 1)
        for call in parser.wait_for_new_answer.call_args_list:
            assert call.kwargs['baseline'] == baseline
