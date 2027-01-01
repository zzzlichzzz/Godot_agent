"""A reversible wire adapter must not discard any captured logger evidence."""
import ast
import base64
import builtins
import hashlib
import json
import ntpath
from pathlib import Path
import posixpath
from types import ModuleType, SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('separator,newline,base,path_module', [
    ('\\', '\r\n', r'C:\sandbox', ntpath), ('/', '\n', '/sandbox', posixpath)])
@pytest.mark.parametrize('relative', ['project', 'fallback-project'])
def test_pinned_native_writer_and_reversible_capture(tmp_path, monkeypatch, separator, newline, base, path_module, relative):
    from tests.py.context.log_capture import transport_log_bytes
    from tests.py.python_maintenance import before_maintenance
    raw = before_maintenance('python/substrate/context/librarian.py',
                             (ROOT / 'python/substrate/context/librarian.py').read_bytes())
    assert len(raw) == 97676
    assert hashlib.sha256(raw).hexdigest() == '340b5dd2be96ebc4fd2e920889b275f66d9f70e4e1284bc11676db6a96551ad9'
    node = next(n for n in ast.parse(raw).body if isinstance(n, ast.FunctionDef) and n.name == '_log_query')
    code = compile(ast.Module(body=[node], type_ignores=[]), '<pinned-native-log-writer>', 'exec')
    data = ModuleType('minilich.ml_data')
    data.storage_dir = lambda root: str(tmp_path)
    parent = ModuleType('minilich')
    parent.ml_data = data
    monkeypatch.setitem(__import__('sys').modules, 'minilich', parent)
    def native_open(*args, **kwargs):
        assert 'newline' not in kwargs  # original writer uses the native IO default
        return builtins.open(*args, newline=newline, **kwargs)
    import os
    namespace = dict(os=SimpleNamespace(path=SimpleNamespace(
        abspath=path_module.abspath, join=os.path.join, isfile=os.path.isfile,
        getsize=os.path.getsize), replace=os.replace), json=json,
        time=SimpleNamespace(strftime=lambda fmt: 'fixed'), open=native_open,
        _LOG_FILE='librarian_log.jsonl', _LOG_MAX_BYTES=100000)
    exec(code, namespace)
    record = {'query': 'русский\\path\n', 'result': 'ok', 'kept': [1, 2]}
    namespace['_log_query'](base + separator + relative, record)
    wire = (tmp_path / 'librarian_log.jsonl').read_bytes()
    expected_native = (json.dumps(dict(record, ts='fixed', root=base + separator + relative),
                                  ensure_ascii=False) + newline).encode('utf-8')
    expected_capture = (json.dumps(dict(record, ts='fixed', root=base + '\\' + relative),
                                   ensure_ascii=False) + '\r\n').encode('utf-8')
    assert wire == expected_native
    from tests.py.context.ask_composition import assert_native_log_lines
    assert_native_log_lines(wire, 1, newline=newline.encode('ascii'))
    captured = transport_log_bytes(wire, base, source_separator=separator, source_newline=newline)
    assert captured == expected_capture
    assert transport_log_bytes(captured, base, source_separator='\\', source_newline='\r\n',
                               target_separator=separator, target_newline=newline) == wire
    assert record == {'query': 'русский\\path\n', 'result': 'ok', 'kept': [1, 2]}


def test_prefix_append_and_payload_changes_remain_byte_exact():
    from tests.py.context.log_capture import transport_log_bytes
    line = b'{"query": "first", "root": "/s/project"}\n'
    original = b'x' * 2048 + line + line
    expected = b'x' * 2048 + b'{"query": "first", "root": "/s\\\\project"}\r\n' * 2
    assert transport_log_bytes(original, '/s', source_separator='/', source_newline='\n') == expected
    changed = transport_log_bytes(original.replace(b'first', b'other', 1), '/s',
                                  source_separator='/', source_newline='\n')
    assert changed == expected.replace(b'first', b'other', 1) and changed != expected
    assert transport_log_bytes(b'x' * 2048, '/s') == b'x' * 2048


@pytest.mark.parametrize('wire', [
    b'{"root": "/foreign/project"}\n', b'{"root": "/s/other"}\n',
    b'{"root": "/s/project"}\r\n', b'{"root": "/s/project"}',
    b'{"root": "/s/project", "later": 1}\n', b'foreign{"root": "/s/project"}\n',
    b'{broken}\n', b'foreign'])
def test_unexpected_log_contract_is_not_normalized_away(wire):
    from tests.py.context.log_capture import transport_log_bytes
    with pytest.raises(ValueError):
        transport_log_bytes(wire, '/s', source_separator='/', source_newline='\n')


def test_project_lookalike_log_remains_raw(tmp_path):
    from tests.py.context.observations import state
    raw = b'{"root": "/foreign/project"}\n'
    (tmp_path / 'librarian_log.jsonl').write_bytes(raw)
    assert state(tmp_path, tmp_path)['files']['librarian_log.jsonl'] == {
        'base64': base64.b64encode(raw).decode('ascii')}


@pytest.mark.parametrize('raw,newline,count,valid', [
    (b'{}\n', b'\n', 1, True),
    (b'{}\r\n', b'\r\n', 1, True),
    (b'{}\n{}\n', b'\n', 2, True),
    (b'{}\r\n{}\r\n', b'\r\n', 2, True),
    (b'{}\n', b'\r\n', 1, False),
    (b'{}\r\n', b'\n', 1, False),
    (b'{}\r\n{}\n', b'\r\n', 2, False),
    (b'{}', b'\n', 1, False),
    (b'{}\n{}\n', b'\n', 1, False),
])
def test_public_native_log_assertion_rejects_foreign_mixed_or_missing_endings(raw, newline, count, valid):
    from tests.py.context.ask_composition import assert_native_log_lines
    if valid:
        assert_native_log_lines(raw, count, newline=newline)
    else:
        with pytest.raises(AssertionError):
            assert_native_log_lines(raw, count, newline=newline)
