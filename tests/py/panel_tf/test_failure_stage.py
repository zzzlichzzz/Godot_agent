"""Only an observed stage can be attributed to a panel turn."""
import json

import pytest

from python.kernel.errors import AppError
from tests.py.panel_tf.test_qwen_turn import setup
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


@pytest.mark.parametrize('response,stage,status', [
    ({'finish_reason': 'interrupted'}, 'transport', 503),
    ({'finish_reason': 'length'}, 'model', 200),
    ({'parse_error': 'thinking_without_answer'}, 'model', 200),
    ({'parse_error': 'res://private'}, 'parser', 200),
    ({'finish_reason': 'error'}, 'unknown', 503),
    ({'action': {'action': 'read_file', 'ranges': []}}, 'model', 422),
    (AppError('internal', 'private'), 'server', 500),
    (AppError('engine_down', 'private'), 'editor', 503),
    (AppError('unavailable', 'interrupted parser transport private', details={'stage': 'private'}), 'unknown', 503),
    (AppError('unavailable', 'private', details={'stage': 'godot_io', 'reason': 'timeout'}), 'editor', 503),
])
def test_last_issue_is_local_and_does_not_follow_the_next_turn(client, cold_tf6, monkeypatch, response, stage, status):
    app, cid, post = setup(client, cold_tf6, monkeypatch)
    project, state = client[1:]
    before = physical(project)
    replies = [response, {}]

    def send(*args, **kwargs):
        item = replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return dict(dict(text='private', raw='private\n===DONE===', done=True, action=None,
                         finish_reason='stop'), **item)

    monkeypatch.setattr(app.extensions['godot_session'].gateway, 'send', send)
    first = post('/chat', chat_id=cid, prompt='private', max_turns=1)
    assert first.status_code == status and 'failure_stage' not in first.json
    assert post('/chat', chat_id=cid, prompt='private').json['state'] == 'final'
    log = (state / 'agent_turn_timings.json').read_text('utf8')
    failed, clean = json.loads(log)
    assert failed.get('failure_stage') == stage and 'failure_stage' not in clean
    assert 'private' not in log and cid not in log and physical(project) == before and not replies


def test_final_unknown_failure_overrides_a_repaired_parse(client, cold_tf6, monkeypatch):
    app, cid, post = setup(client, cold_tf6, monkeypatch)
    replies = iter([dict(parse_error='private'), dict(finish_reason='error')])
    monkeypatch.setattr(app.extensions['godot_session'].gateway, 'send', lambda *a, **kw: next(replies))
    assert post('/chat', chat_id=cid, prompt='private').status_code == 503
    row, = json.loads((client[2] / 'agent_turn_timings.json').read_bytes())
    assert row.get('failure_stage') == 'unknown'


def test_repair_keeps_the_observed_issue_and_stop_is_not_a_failure(client, cold_tf6, monkeypatch):
    app, cid, post = setup(client, cold_tf6, monkeypatch)
    session = app.extensions['godot_session']
    replies = [dict(parse_error='private'), dict(done=True, raw='ok\n===DONE===', text='ok'),
               dict(finish_reason='interrupted')]

    def send(*args, **kwargs):
        packet = replies.pop(0)
        if not replies:
            assert session.turns.stop('b'*32)
        return packet

    monkeypatch.setattr(session.gateway, 'send', send)
    assert post('/chat', chat_id=cid, prompt='private').json['answer'] == 'ok'
    assert post('/chat', chat_id=cid, prompt='private', turn_id='b'*32).json['stopped']
    repaired, stopped = json.loads((client[2] / 'agent_turn_timings.json').read_bytes())
    assert repaired['outcome'] == 'final' and repaired.get('failure_stage') == 'parser'
    assert stopped['outcome'] == 'stopped' and 'failure_stage' not in stopped and not replies
