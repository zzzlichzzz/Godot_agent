"""The current POST must survive both CDP delivery paths, including a split SSE boundary."""
import base64
import json
from types import SimpleNamespace
from unittest.mock import Mock

import brotli
import pytest

from .b3_reference import CDP
from .runtime_cases import references


def event(content, status='finished', **kw):
    delta = dict(phase='answer', content=content, status=status)
    return 'data: '+json.dumps(dict(choices=[dict(delta=delta)], **kw), ensure_ascii=False)+'\n\n'


URL = 'https://chat.qwen.ai/api/v2/chat/completions?chat_id=bound'
REPLY = event('текст 🎲', 'typing') + event('!')
DONE = 'data: [DONE]\n\n'
COMPRESSED = brotli.compress((REPLY+DONE).encode())


def start(monitor, cdp):
    cdp.handlers['Network.requestWillBeSent'](dict(requestId='owned',request=dict(method='POST', url=URL)))
    cdp.handlers['Network.responseReceived'](dict(requestId='owned',response=dict(
        status=200, url=URL, mimeType='text/event-stream')))
    assert monitor._stream_done['owned'].wait(2)


@pytest.mark.parametrize('fallback', [False, True], ids=['stream', 'body'])
@pytest.mark.parametrize('data,expected', [
    (': heartbeat\n\n'+REPLY+DONE, ('текст 🎲!',)),
    ((REPLY+DONE).replace('\n', '\r\n'), ('текст 🎲!',)),
    ('data: {"response.created":{"response_id":"b","response_index":1}}\n\n'
     +'data: {"response.created":{"response_id":"a","response_index":0}}\n\n'
     +event('B', response_id='b')+event('A', response_id='a'), ('A','B')),
    (REPLY[:-1], ()), (REPLY+'data: {"secret"\n\n', ()), (DONE+REPLY, ()),
    (REPLY+DONE+DONE, ()), (REPLY+'event: error\ndata: {"message":"secret"}\n\n', ()),
    (REPLY+'data: {"choices":false}\n\n', ()), (REPLY+event('more'), ()),
    (REPLY+'data: {"response.created":{"response_id":"b"}}\n\n', ()),
    (REPLY+'data: {"response.created":{"response_id":"b","response_index":[]}}\n\n'+event('B', response_id='b'), ()),
    (REPLY+'data: {"choices":[{"delta":{"phase":"answer","status":"error"}}],"response_id":"b"}\n\n'
     +event('B', response_id='b'), ()),
    ('event: message\n'+REPLY.replace('"choices": ', '"choices":\ndata: ')+DONE, ('текст 🎲!',)),
    (COMPRESSED, ('текст 🎲!',)), (COMPRESSED[:-1], ()),
], ids=['done','crlf','branches','unterminated','bad-json','early-end','second-end','error-event',
        'bad-choices','extra-delta','incomplete-branch','bad-index','failed-branch','multiline','brotli','truncated-br'])
def test_monitor_releases_only_complete_events(fallback, data, expected, capsys):
    with references():
        from python.substrate.llm.browser.qwen_turn import TurnMonitor
        raw = data.encode() if isinstance(data, str) else data
        cdp = CDP(body=raw, fallback=fallback)
        monitor = TurnMonitor(cdp)
        start(monitor, cdp)
        if not fallback:
            for byte in raw:
                chunk = base64.b64encode(bytes([byte])).decode()
                cdp.handlers['Network.dataReceived'](dict(requestId='owned', data=chunk))
        assert not monitor.completed('owned')
        monitor._finish_request('owned')
        assert not monitor.is_generating() and not monitor.completed('other')
        assert monitor.completed('owned') == expected
        if not expected:
            assert monitor.message_status() == 'FAILED'
        out, err = capsys.readouterr()
        assert 'Traceback' not in err and 'secret' not in out+err


@pytest.fixture
def delivery():
    with references():
        from python.substrate.llm.parsers.qwen_delivery import QwenDelivery
        cdp = CDP(buffered=(REPLY+DONE).encode())
        cdp.is_alive = lambda: True
        parser = QwenDelivery()
        parser.watch = SimpleNamespace(cdp=cdp, current='owned', failure=None)
        parser._monitor = parser._ensure_monitor()
        start(parser._monitor, cdp)
        yield parser


def test_one_monitor_per_turn(delivery):
    handlers = dict(delivery.watch.cdp.handlers)
    assert delivery._ensure_monitor() is delivery._monitor
    assert delivery.watch.cdp.handlers == handlers
    delivery._monitor._finish_request('owned')
    assert delivery._completed() == ('текст 🎲!',)


def test_valid_end_arriving_while_checking_progress(delivery, monkeypatch):
    monitor = delivery._monitor
    snapshot = monitor.is_generating
    def close_before_read():
        monitor._finish_request('owned')
        return snapshot()
    monkeypatch.setattr(monitor, 'is_generating', close_before_read)
    delivery.choices = Mock()
    delivery.page = SimpleNamespace(dispatched=True)
    monkeypatch.setattr(delivery, '_check_notice', lambda driver: None)
    delivery.check_wait(None)
    assert delivery._completed() == ('текст 🎲!',)
    delivery.choices.resolve.assert_called_once()
