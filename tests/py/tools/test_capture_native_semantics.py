"""Historical semantic capture must not use replacement code or mutable inputs."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('capture_native_semantics',
    ROOT/'tools/capture_native_semantics.py')
TOOL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TOOL)


@pytest.fixture
def source_case(monkeypatch):
    path, before, after = TOOL.PATHS[0], b'old\r\nline\rthird\n', b'new\r\nline\rthird\n'
    observed, reads = [], []
    def handlers(text):
        observed.append(text)
        return ['_on_old'] if text.startswith('old') else []
    native = SimpleNamespace(extract_handlers=handlers,
        _collect_custom_signals=lambda texts: {'event'},
        _method_connected_in_code=lambda method, texts: next(iter(texts.values())).startswith('old'))
    old = TOOL.extract(native, path, before, ('_on_old',))
    observed.clear()
    def load_reference(raw, pin):
        assert raw == b'reference'
        assert pin == {'bytes': 19866,
            'sha256': 'dbd502afeca7fa2fe97d49a995438c551d313d1713e6591865ab2bf3b053067b'}
        return native
    def reader(commit, name):
        reads.append((commit, name))
        if name == TOOL.REFERENCE_PATH:
            return b'reference'
        assert name == path
        return before if commit == TOOL.BEFORE_COMMIT else after
    monkeypatch.setattr(TOOL, 'PATHS', (path,))
    monkeypatch.setattr(TOOL, 'original_facts', lambda: {path: old})
    monkeypatch.setattr(TOOL, 'load_reference', load_reference)
    return path, before, after, old, reader, reads, observed


def test_capture_reads_both_fixed_revisions_and_restores_raw_line_endings(source_case):
    path, before, after, old, reader, reads, observed = source_case
    result = TOOL.capture(reader)
    spec = result['files'][path]
    assert reads == [(TOOL.REFERENCE_COMMIT, TOOL.REFERENCE_PATH),
        (TOOL.BEFORE_COMMIT, path), (TOOL.AFTER_COMMIT, path)]
    assert observed == ['old\nline\nthird\n', 'new\nline\nthird\n']
    assert spec['before'] == old
    assert spec['after']['handlers'] == []
    assert spec['after']['connected'] == {'_on_old': False}
    lines = after.decode('utf-8').splitlines(True)
    for start, end, previous in reversed(spec['reverse']):
        lines[start:end] = [previous]
    assert ''.join(lines).encode('utf-8') == before


@pytest.mark.parametrize('field', ['bytes', 'handlers'])
def test_capture_refuses_input_pin_or_old_golden_mismatch(source_case, field):
    path, _, _, old, reader, reads, _ = source_case
    old[field] = 0 if field == 'bytes' else ['invented']
    with pytest.raises(ValueError, match='original pin|original golden'):
        TOOL.capture(reader)
    assert reads == [(TOOL.REFERENCE_COMMIT, TOOL.REFERENCE_PATH), (TOOL.BEFORE_COMMIT, path)]


def test_capture_refuses_changed_reference_before_execution_or_source_reads():
    reads = []
    def reader(commit, path):
        reads.append((commit, path))
        return b'raise AssertionError("must not execute")'
    with pytest.raises(ValueError, match='frozen pin'):
        TOOL.capture(reader)
    assert reads == [(TOOL.REFERENCE_COMMIT, TOOL.REFERENCE_PATH)]
