"""A one-shot summary remains read-only; failures store only a closed local label."""
import json
from types import SimpleNamespace

from flask import Blueprint, Flask
import pytest

from python.channels.http.session import HttpSession
from python.channels.http.write_report import register
from python.runtime.write_feedback import install
from python.substrate.panel_timings import TimingLog

ACTION_REJECTED_NOTICE = ('Изменения применены. Ответ модели содержал запрос на дополнительное действие, '
    'поэтому этот шаг не выполнялся. Если нужно продолжить, отправьте новое сообщение — агент обработает '
    'его через обычный предпросмотр и подтверждение.')


@pytest.mark.parametrize('mode', ['ok','destination_changed','incomplete','parse_error',
    'action_rejected','empty','provider_error','cancelled'])
def test_summary_failure_is_not_an_invitation_to_repeat_a_write(tmp_path, mode):
    session = HttpSession()
    url = 'https://chat.deepseek.com/a/chat/s/test'
    record = dict(id='test', kind='site', site_id='deepseek', url=url)
    calls = []

    def send(prompt, **kwargs):
        calls.append(prompt)
        if mode == 'provider_error':
            raise RuntimeError('PRIVATE exception with res://secret-file')
        if mode == 'cancelled':
            assert session.turns.stop(None)
        return dict(text='' if mode == 'empty' else 'Completed.',
            action={'action':'read_file','path':'res://private'} if mode == 'action_rejected' else None,
            finish_reason=None if mode == 'incomplete' else 'stop', done=mode != 'incomplete',
            parse_error='PRIVATE parse error' if mode == 'parse_error' else None)

    gateway = SimpleNamespace(_record=record, current_driver=lambda:None, send=send,
        selected_page=SimpleNamespace(cid='other' if mode=='destination_changed' else 'test',
            require=lambda *args:None))
    install(session, gateway, lambda:record, 'Existing instructions')
    writer = TimingLog(tmp_path/'profile', tmp_path/'project')
    session.timing_writer = writer.append
    ticket = dict(chat_id='test', entry_id='committed')
    session.report_ticket = (ticket, url, dict(state='COMMITTED', changed_files=1))
    session.last_receipt = ticket
    app = Flask(__name__)
    bp = Blueprint('report', __name__)
    register(bp, session)
    app.register_blueprint(bp)
    client = app.test_client()
    result = client.post('/chat/report', json=ticket)
    assert result.status_code == 200
    if mode == 'ok':
        assert result.json.get('answer') == 'Completed.'
    elif mode == 'action_rejected':
        assert result.json.get('answer') == ACTION_REJECTED_NOTICE
        assert 'read_file' not in result.get_data(as_text=True)
    else:
        assert result.json.get('report_warning')
    if mode == 'action_rejected':
        assert 'additional' not in result.json['answer']
    assert len(calls) == (0 if mode=='destination_changed' else 1)
    assert session.pending is None and session.report_ticket is None
    assert client.post('/chat/report', json=ticket).status_code == 409
    assert len(calls) <= 1  # No continuation, dispatch or retry from a summary action/error.
    row, = json.loads(writer.path.read_text())
    assert row['summary_result'] == mode
    assert row['outcome'] == ('final' if mode=='ok' else 'error')
    assert row.keys() == {'kind','outcome','utc_s','total_ms','chars','first_text_ms',
        'visible_done_ms','verify_ms','summary_result'}
    assert 'PRIVATE' not in writer.path.read_text() + result.get_data(as_text=True)
