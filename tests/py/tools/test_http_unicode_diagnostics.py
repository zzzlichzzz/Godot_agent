"""Provider diagnostic text cannot crash an HTTP server on a legacy console."""
import io
import sys

from python.channels.http import exe_bootstrap
from python.kernel.errors import AppError


def test_non_latin_provider_error_with_cp1251_stdout(monkeypatch):
    data=io.BytesIO()
    stream=io.TextIOWrapper(data,encoding='cp1251',errors='strict')
    monkeypatch.setattr(sys,'stdout',stream)
    def diagnostic(_args):
        print('Provider diagnostic: 不支持此协议')
        raise AppError('unavailable','unavailable')
    monkeypatch.setattr(exe_bootstrap,'_configuration',diagnostic)
    assert exe_bootstrap.main(['--project','owned-project'])==2
    stream.flush()
    assert stream.encoding=='cp1251'
    assert b'Provider diagnostic: ' in data.getvalue()
    assert b'\\u4e0d' in data.getvalue()
