"""Check every receipt before undoing even the last successful operation."""
import pytest

from python.channels.http.app import create_app
from python.kernel.wal_log import state_of
from python.runtime.bootstrap import build_agent, default_ports
from tests.py.transfer_t1.test_turn import OfflineGateway, packet
from tests.py.transfer_t1.test_write import client, physical


@pytest.mark.parametrize('fault', ['source', 'destination', 'backup', 'missing_receipt', 'single_move', 'interrupted'])
def test_conflict_before_first_inverse_and_clean_retry(client, fault, monkeypatch):
    _, project, state = client
    before = physical(project)
    token = 'SYNTHETIC-HTTP-T1-NOT-A-REAL-SECRET'
    state.mkdir(exist_ok=True)
    (state / 'godot_agent_token.txt').write_text(token, encoding='utf8')
    ports = default_ports(project, 'cli', state_dir=state)
    move = dict(action='move_file', path='res://hero.gd', dest='res://player.gd')
    create = dict(action='create_file', path='res://other.gd', content='extends Node\n')
    action = move if fault == 'single_move' else dict(action='transaction', operations=[move, create])
    ports['chat_gateway'] = OfflineGateway([packet(action)])
    agent = build_agent(project, profile='cli', state_dir=state, ports=ports)
    app = create_app(project, state, agent=agent, native_routes=False, project_writer=ports['writer'])
    http = app.test_client()

    def post(route, **data):
        return http.post('/chat' + route, json=data, headers={'X-Agent-Token': token})

    pending = post('', text='Move the file.')
    assert pending.json.get('pending_confirmation') and physical(project) == before, pending.json
    applied = post('/confirm', approved=True)
    assert applied.json['state'] == 'COMMITTED', applied.json
    entry = applied.json['entry_id']
    plan = entry.split('#')[0]
    journal = ports['journal']
    assert post('/rollback/preview', entry_id=entry).json['blocked'] is False
    if fault == 'interrupted':
        committed = physical(project)
        expected_order = [r['receipt']['step_id'] for r in reversed(journal.read(plan)) if r['state'] == 'RECEIPT']
        append = journal.append
        def stop_after_inverse(plan_id, record):
            append(plan_id, record)
            if record['state'] == 'RESTORED':
                raise KeyboardInterrupt
        with monkeypatch.context() as interrupted:
            interrupted.setattr(journal, 'append', stop_after_inverse)
            with pytest.raises(KeyboardInterrupt):
                agent.call('write_rollback', {'entry_id': entry})
        interrupted_log = journal.read(plan)
        assert state_of(interrupted_log) == 'ROLLING_BACK'
        assert [r['path'] for r in interrupted_log if r['state'] == 'RESTORED'] == expected_order[:1]
        first = expected_order[0].removeprefix('res://')
        partial = physical(project)
        assert partial != before and partial != committed
        assert first in committed and first not in partial and first not in before
        build_agent(project, profile='cli', state_dir=state)
        records = journal.read(plan)
        assert state_of(records) == 'ROLLED_BACK' and physical(project) == before
        paths = [r['path'] for r in records if r['state'] == 'RESTORED']
        assert paths == expected_order and len(paths) == len(set(paths)) >= 2
        return
    if fault == 'backup':
        token_path = next(r['receipt']['undo_token'] for r in journal.read(plan)
                          if r.get('receipt', {}).get('step_id') == move['path'])
        target = state / 'cli/backup' / token_path
    elif fault == 'missing_receipt':
        from pathlib import Path
        target = Path(journal.path(plan))
    else:
        target = project / ('player.gd' if fault == 'destination' else 'hero.gd')
    original = target.read_bytes() if target.exists() else None
    if fault == 'missing_receipt':
        import json
        target.write_bytes(b''.join(line for line in original.splitlines(True)
                                    if json.loads(line).get('receipt', {}).get('step_id') != move['path']))
    else:
        target.write_bytes(b'foreign bytes\n')
    changed, log = physical(project), journal.read(plan)
    preview = post('/rollback/preview', entry_id=entry)
    refused = post('/rollback', entry_id=entry)
    assert refused.status_code == 409 and physical(project) == changed, refused.json
    assert state_of(log) == 'COMMITTED' and journal.read(plan) == log
    assert preview.json['found'] and preview.json['blocked']
    assert post('/rollback/preview', entry_id=entry).json['blocked']
    if original is None:
        target.unlink()
    else:
        target.write_bytes(original)
    assert post('/rollback/preview', entry_id=entry).json['blocked'] is False
    assert post('/rollback', entry_id=entry).status_code == 200
    assert state_of(journal.read(plan)) == 'ROLLED_BACK' and physical(project) == before
