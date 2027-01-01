"""The capture tool reads only fixed history and rejects changed old pins."""
import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('capture_python_maintenance', ROOT / 'tools/capture_python_maintenance.py')
capture = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(capture)


def test_capture_reads_fixed_commits_and_preserves_raw_line_endings(monkeypatch):
    before = b'raise AssertionError("must not execute")\r\nold\n'
    after = b'raise AssertionError("must not execute")\r\nnew\nextra\r\n'
    paths = ('python/runtime/bootstrap.py', 'python/substrate/llm/parsers/kimi_parser.py')
    monkeypatch.setattr(capture, 'pinned_preimages', lambda: {p: capture.identity(before) for p in paths})
    reads = []
    def read_source(commit, path):
        reads.append((commit, path))
        return after if commit == capture.AFTER_COMMIT else before
    result = capture.capture(read_source)
    assert reads == [(capture.BOOTSTRAP_COMMIT, paths[0]), (capture.AFTER_COMMIT, paths[0]),
        (capture.BASE_COMMIT, paths[1]), (capture.AFTER_COMMIT, paths[1])]
    for spec in result.values():
        lines = after.decode('utf-8').splitlines(True)
        for start, end, previous in reversed(spec['reverse']):
            lines[start:end] = [previous]
        assert ''.join(lines).encode('utf-8') == before
        assert spec['before'] == capture.identity(before)
        assert spec['after'] == capture.identity(after)


def test_capture_rejects_historical_pin_drift_before_reading_later_source(monkeypatch):
    path = 'python/runtime/bootstrap.py'
    monkeypatch.setattr(capture, 'pinned_preimages', lambda: {path: capture.identity(b'old\r\n')})
    reads = []
    def read_source(commit, source):
        reads.append((commit, source))
        return b'old\n'
    with pytest.raises(ValueError, match='existing pin'):
        capture.capture(read_source)
    assert reads == [(capture.BOOTSTRAP_COMMIT, path)]


def test_real_preimages_cover_only_the_eleven_reviewed_sources():
    pins = capture.pinned_preimages()
    assert set(pins) == {
        *(f'python/substrate/llm/parsers/{name}.py' for name in capture.PARSERS),
        *(f'python/substrate/code_intel/{name}.py' for name in capture.REFACTORS),
        *capture.CONTEXT_PATHS,
        'python/substrate/llm/api/md_to_bbcode.py', 'python/substrate/llm/api/chat_store.py',
        'python/runtime/bootstrap.py'}
    assert len(pins) == 11


def test_only_chat_store_uses_the_later_receipt_commit(monkeypatch):
    paths = ('python/substrate/llm/api/chat_store.py', 'python/substrate/llm/api/md_to_bbcode.py')
    monkeypatch.setattr(capture, 'pinned_preimages', lambda: dict.fromkeys(paths, capture.identity(b'old\n')))
    reads = []

    def read_source(commit, path):
        reads.append((commit, path))
        return b'old\n' if commit == capture.BASE_COMMIT else b'new\n'

    result = capture.capture(read_source)
    receipt = '149535cc6cf73d9b5be3d5e36a45a262c61a4f92'
    assert reads == [(capture.BASE_COMMIT, paths[0]), (receipt, paths[0]),
                     (capture.BASE_COMMIT, paths[1]), (capture.AFTER_COMMIT, paths[1])]
    assert result[paths[0]]['source']['after_commit'] == receipt
    assert result[paths[1]]['source']['after_commit'] == capture.AFTER_COMMIT


def test_only_context_paths_use_the_reviewed_performance_commit(monkeypatch):
    paths = capture.CONTEXT_PATHS
    before = b'old\n'
    after = b'new\n'
    monkeypatch.setattr(capture, 'pinned_preimages',
                        lambda: dict.fromkeys(paths, capture.identity(before)))
    reads = []

    def read_source(commit, path):
        reads.append((commit, path))
        return after if commit == capture.CONTEXT_AFTER_COMMIT else before

    result = capture.capture(read_source)
    assert reads == [(capture.BASE_COMMIT, paths[0]), (capture.CONTEXT_AFTER_COMMIT, paths[0]),
                     (capture.BASE_COMMIT, paths[1]), (capture.CONTEXT_AFTER_COMMIT, paths[1])]
    assert all(result[path]['source']['after_commit'] == capture.CONTEXT_AFTER_COMMIT
               for path in paths)
