"""Protocol stdout stays JSON-only; native diagnostics remain visible on stderr."""
import io
import json
import sys
from types import SimpleNamespace

import pytest

from python.channels.mcp.stdio import main, serve_stdio


NOTICE = '\u0414\u0438\u0430\u0433\u043d\u043e\u0441\u0442\u0438\u043a\u0430 json_repair'


def wire():
    return io.BytesIO((json.dumps({'jsonrpc': '2.0', 'id': 7, 'method': 'tools/call',
                                  'params': {'name': 'test', 'arguments': {}}}) + '\n').encode('ascii'))


class NoisyAgent:
    def __init__(self, error=None):
        self.error = error

    def disabled(self):
        return {}

    def call(self, name, arguments):
        assert (name, arguments) == ('test', {})
        print(NOTICE, flush=True)
        if self.error:
            raise self.error('native failure')
        return {'ok': True, 'result': '\u041e\u0442\u0432\u0435\u0442 \U0001f9ea'}


def assert_reply(text):
    rows = [json.loads(line) for line in text.splitlines()]
    assert len(rows) == 1 and rows[0]['id'] == 7
    assert json.loads(rows[0]['result']['content'][0]['text']) == {
        'ok': True, 'result': '\u041e\u0442\u0432\u0435\u0442 \U0001f9ea'}


def test_default_protocol_stdout_never_contains_native_diagnostics(monkeypatch):
    output, errors = io.BytesIO(), io.BytesIO()
    stdout = io.TextIOWrapper(output, encoding='cp1251', newline='\n', write_through=True)
    stderr = io.TextIOWrapper(errors, encoding='utf-8', newline='\n', write_through=True)
    with monkeypatch.context() as patch:
        patch.setattr(sys, 'stdout', stdout)
        patch.setattr(sys, 'stderr', stderr)
        serve_stdio(NoisyAgent(), input_stream=wire())
    assert_reply(output.getvalue().decode('utf-8'))
    assert errors.getvalue().decode('utf-8') == NOTICE + '\n'


def test_explicit_protocol_stream_also_reserves_global_stdout(capsys):
    output = io.StringIO()
    serve_stdio(NoisyAgent(), wire(), output)
    captured = capsys.readouterr()
    assert_reply(output.getvalue())
    assert captured.out == '' and captured.err == NOTICE + '\n'


@pytest.mark.parametrize('error', [RuntimeError, KeyboardInterrupt])
def test_diagnostic_redirection_restores_stdout_after_failure(error, capsys):
    original = sys.stdout
    with pytest.raises(error, match='native failure'):
        serve_stdio(NoisyAgent(error), wire(), io.StringIO())
    assert sys.stdout is original
    captured = capsys.readouterr()
    assert captured.out == '' and captured.err == NOTICE + '\n'


def test_main_routes_startup_and_call_diagnostics_to_utf8_stderr(monkeypatch, tmp_path):
    import python.runtime.bootstrap as bootstrap
    output, errors = io.BytesIO(), io.BytesIO()
    stdout = io.TextIOWrapper(output, encoding='cp1251', newline='\n', write_through=True)
    stderr = io.TextIOWrapper(errors, encoding='cp1251', newline='\n', write_through=True)

    def build(*args, **kwargs):
        print(NOTICE, flush=True)
        return NoisyAgent()

    with monkeypatch.context() as patch:
        patch.setattr(bootstrap, 'default_ports', lambda *args, **kwargs: {})
        patch.setattr(bootstrap, 'build_agent', build)
        patch.setattr(sys, 'stdin', SimpleNamespace(buffer=wire()))
        patch.setattr(sys, 'stdout', stdout)
        patch.setattr(sys, 'stderr', stderr)
        assert main(['--project', str(tmp_path / 'project'), '--state', str(tmp_path / 'state')]) == 0
    assert_reply(output.getvalue().decode('utf-8'))
    assert errors.getvalue().decode('utf-8') == (NOTICE + '\n') * 2
