"""Local spelling repair still produces only an ordinary read-consent ticket."""
import json

import pytest

from .test_model_command_feedback import conversation
from .tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


@pytest.mark.parametrize('name,canonical,args', [
    ('read_files_content', 'read_file', {'path': 'res://hero.gd'}),
    ('read_file_content', 'read_file', {'path': 'res://hero.gd'}),
    ('read_flie', 'read_file', {'path': 'res://hero.gd'}),
    ('READ-FILE', 'read_file', {'path': 'res://hero.gd'}),
    ('seach_project', 'search_project', {'query': 'PRIVATE_FIXTURE'}),
])
def test_explicit_read_name_is_corrected_in_one_send_but_not_executed(
        client, cold_tf6, monkeypatch, name, canonical, args):
    session, post, sent = conversation(client, cold_tf6, monkeypatch, [
        dict(action=name, **args), 'Fallback fixture answer.'])
    before = physical(client[1])
    response = post('/chat', prompt='Проверь предложение')
    assert response.status_code == 200, response.json
    assert len(sent) == 1 and response.json.get('read_request'), response.json
    ticket = response.json['read_request']
    assert {k: v for k, v in ticket['action'].items() if k != 'paths'} == dict(action=canonical, **args)
    if 'paths' in ticket['action']:
        assert ticket['action']['paths'] == [args['path']]
    if name != 'READ-FILE':  # The pinned native parser already normalizes this spelling.
        assert name in json.dumps(response.json, ensure_ascii=False)
    assert session.pending is None and physical(client[1]) == before
    declined = post('/chat/read/decision', request_id=ticket['id'], approved=False)
    assert declined.status_code == 200 and session.ticket is None
    assert len(sent) == 1 and physical(client[1]) == before


def test_repaired_name_does_not_repair_bad_argument_values(client, cold_tf6, monkeypatch):
    good = dict(action='list_files', max_entries=1)
    session, post, sent = conversation(client, cold_tf6, monkeypatch, [
        dict(action='seach_project', query='PRIVATE_FIXTURE', max_results='several'), good])
    before = physical(client[1])
    response = post('/chat', prompt='Проверь предложение')
    assert response.status_code == 200, response.json
    assert len(sent) == 2 and 'max_results' in sent[-1] and 'PRIVATE_FIXTURE' not in sent[-1]
    assert response.json['read_request']['action'] == good and session.pending is None
    assert physical(client[1]) == before


@pytest.mark.parametrize('raw', [
    'Пример JSON: {"action":"read_files_content","path":"res://hero.gd"}\n===DONE===',
    '```json\n{"action":"read_flie","path":"res://hero.gd"}\n```\n===DONE===',
    dict(action='patch_flie', path='res://hero.gd', content='must not be written'),
    dict(action='transaction', operations=[dict(action='read_flie', path='res://hero.gd')]),
])
def test_examples_writes_and_nested_operations_never_gain_read_tickets(
        client, cold_tf6, monkeypatch, raw):
    session, post, sent = conversation(client, cold_tf6, monkeypatch, [raw, 'Fixture final.'])
    before = physical(client[1])
    response = post('/chat', prompt='Разбери пример')
    assert response.status_code == 200, response.json
    assert not response.json.get('read_request') and not response.json.get('pending_action')
    assert session.pending is None and session.ticket is None
    assert physical(client[1]) == before
