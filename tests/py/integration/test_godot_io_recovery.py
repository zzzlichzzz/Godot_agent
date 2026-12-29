"""A lost reply never authorizes a second write or poisons the next call."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import errno
from io import BytesIO
from queue import Empty, Queue
from threading import Event
from types import SimpleNamespace

import pytest

from python.kernel.errors import AppError
from python.substrate.engine import file_session
from python.substrate.fs import godot_io as io


@pytest.fixture
def sessions(monkeypatch):
    monkeypatch.setattr(io, 'engine', lambda: 'godot')
    monkeypatch.setattr(io, '_sessions', OrderedDict())
    events = []

    class Session:
        def __init__(self, *_):
            events.append('open')

        def request(self, packet):
            events.append(packet['op'])
            return self.reply()

        def close(self):
            events.append('close')

    monkeypatch.setattr(io, 'Session', Session)
    return Session, events


@pytest.mark.parametrize('failure,reason', [
    (Empty(), 'timeout'), (EOFError(), 'disconnected'), (BrokenPipeError('private'), 'disconnected'),
    (ValueError('private'), 'invalid_reply'), ({}, 'invalid_reply'), (None, 'invalid_reply'),
    ({'value': None}, 'invalid_reply'), ({'value': 'ok'}, 'invalid_reply'), ({'value': False}, 'invalid_reply'),
    ({'value': True, 'errno': 2}, 'invalid_reply'), ({'errno': 'private'}, 'invalid_reply'),
])
def test_lost_write_reply_not_retried_even_with_waiting_reader(sessions, failure, reason):
    session, events = sessions
    waiting = Event()
    started = Event()

    def reply(self):
        if events[-1] == 'stat':
            return {'value': 'file'}
        started.set()
        assert waiting.wait(5)
        if isinstance(failure, BaseException):
            raise failure
        return failure

    def read():
        waiting.set()
        return io.request('private', 'stat', 'private')

    session.reply = reply
    with ThreadPoolExecutor(max_workers=2) as pool:
        write = pool.submit(io.request, 'private', 'rename', 'private', dest='other')
        assert started.wait(5)
        reader = pool.submit(read)
        with pytest.raises(AppError) as error:
            write.result(timeout=5)
        assert reader.result(timeout=5) == 'file'
    assert error.value.kind == 'unavailable'
    assert error.value.details == {'stage': 'godot_io', 'reason': reason}
    assert 'private' not in str(error.value.payload())
    assert events == ['open', 'rename', 'close', 'open', 'stat']


def test_godot_file_error_keeps_working_session(sessions):
    session, events = sessions
    session.reply = lambda self: {'errno': errno.EACCES}
    with pytest.raises(PermissionError):
        io.request('game', 'read', 'main.gd')
    session.reply = lambda self: {'value': ''}
    assert io.request('game', 'stat', 'missing') == ''
    assert events == ['open', 'read', 'stat']


@pytest.mark.parametrize('bad', ['bad-encoded-data', 'YWJjZA==', 42])
def test_malformed_or_oversized_read_requires_fresh_session(sessions, tmp_path, bad):
    session, events = sessions
    files = io.GodotFiles(tmp_path, max_bytes=3)
    session.reply = lambda self: {'value': bad}
    with pytest.raises(AppError) as error:
        files.read_raw('private')
    assert error.value.details == {'stage': 'godot_io', 'reason': 'invalid_reply'}
    session.reply = lambda self: {'value': 'YWJj'}
    assert files.read_raw('private') == b'abc'
    assert events == ['open', 'read', 'close', 'open', 'read']


def test_bad_classdb_response_cannot_escape_validation_or_be_cached(monkeypatch):
    session = file_session.Session.__new__(file_session.Session)
    session.proc = SimpleNamespace(stdin=BytesIO())
    session.responses = Queue()
    session._classdb = None
    session.close = lambda: None
    monkeypatch.setattr(io, 'engine', lambda: 'godot')
    for raw in (b'null', b'{"value":{},"errno":2}', b'{"value":null}', b'{"value":{}}', b'[' * 2000):
        monkeypatch.setattr(io, '_sessions', OrderedDict({('godot', 'game'): session}))
        session.responses.put(raw)
        with pytest.raises(AppError) as error:
            io.request('game', 'classdb')
        assert error.value.details == {'stage': 'godot_io', 'reason': 'invalid_reply'}
        assert session._classdb is None and not io._sessions
    io._sessions['godot', 'game'] = session
    session.responses.put(b'{"value":{"godot_version":"4.8","classes":{"Node":{}}}}')
    io.request('game', 'classdb')['classes'].clear()
    assert io.request('game', 'classdb')['classes'] == {'Node': {}}


def test_missing_binary_is_distinct_from_failed_start(tmp_path, monkeypatch):
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', str(tmp_path / 'private'))
    with pytest.raises(io.MissingGodot) as error:
        io.engine()
    assert error.value.details == {'stage': 'godot_start', 'reason': 'missing'}
    assert 'private' not in str(error.value.payload())


def test_failed_launch_has_no_process_output_or_path(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError('private')
    monkeypatch.setattr(file_session.subprocess, 'Popen', fail)
    monkeypatch.setattr(file_session.tempfile, 'tempdir', str(tmp_path))
    with pytest.raises(AppError) as error:
        file_session.Session('private', 'private')
    assert error.value.kind == 'unavailable'
    assert error.value.details == {'stage': 'godot_start', 'reason': 'launch'}
    assert 'private' not in str(error.value.payload()) and not list(tmp_path.iterdir())
