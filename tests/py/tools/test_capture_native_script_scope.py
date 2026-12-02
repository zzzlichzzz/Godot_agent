"""The scope capture cannot silently substitute the replacement as its oracle."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('capture_native_script_scope', ROOT / 'tools/capture_native_script_scope.py')
TOOL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TOOL)


def test_capture_reads_only_fixed_historical_inputs_and_calls_native_functions(monkeypatch):
    reads, observed = [], []
    def read_source(commit, path):
        reads.append((commit, path))
        return b'frozen reference' if path == TOOL.REFERENCE_PATH else b'one\r\ntwo\rthree\n'
    def handlers(text):
        observed.append(text)
        return ['_on_event']
    def signals(texts):
        assert list(texts.values()) == ['one\ntwo\nthree\n']
        return {'z_event', 'a_event'}
    def connected(method, texts):
        assert list(texts.values()) == ['one\ntwo\nthree\n']
        return method == '_on_event'
    def load_reference(raw, pin):
        assert raw == b'frozen reference'
        assert pin == {'bytes': 19866, 'sha256': 'dbd502afeca7fa2fe97d49a995438c551d313d1713e6591865ab2bf3b053067b'}
        return SimpleNamespace(extract_handlers=handlers, _collect_custom_signals=signals,
            _method_connected_in_code=connected)
    monkeypatch.setattr(TOOL, 'load_reference', load_reference)
    result = TOOL.capture(read_source)
    assert reads == [(TOOL.REFERENCE_COMMIT, TOOL.REFERENCE_PATH)] + [
        (TOOL.SOURCE_COMMIT, path) for path in TOOL.PATHS]
    assert observed == ['one\ntwo\nthree\n'] * 5
    for fact in result['script_facts']:
        assert (fact['LF'], fact['CRLF']) == (2, 1)
        assert fact['handlers'] == ['_on_event']
        assert fact['custom_signals'] == ['a_event', 'z_event']
        assert fact['connected'] == {'_on_button_pressed': False, '_on_my_event': False, '_on_event': True}


def test_capture_refuses_changed_reference_before_importing_or_reading_inputs():
    reads = []
    def read_source(commit, path):
        reads.append((commit, path))
        return b'raise AssertionError("must never execute")'
    with pytest.raises(ValueError, match='frozen pin'):
        TOOL.capture(read_source)
    assert reads == [(TOOL.REFERENCE_COMMIT, TOOL.REFERENCE_PATH)]
