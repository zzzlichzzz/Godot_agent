"""Fixture capture reads historical endpoints and validates independent old pins."""
import importlib.util
from pathlib import Path

import pytest

from tests.py.panel_tf.source_inputs import _before_revision


ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('capture_native_maintenance',
    ROOT/'tools/capture_native_maintenance.py')
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


def test_capture_uses_only_named_historical_commits_and_preserves_raw_newlines(monkeypatch):
    path = 'sample.gd'
    before = b'extends Node\r\nfunc old():\r\n\tpass\r\n'
    after = b'extends Node\r\nfunc new():\n\tpass\r\n'
    calls = []
    monkeypatch.setattr(capture, 'PATHS', (path,))
    monkeypatch.setattr(capture, 'pinned_preimages', lambda: {path: capture.identity(before)})

    def read(commit, requested_path):
        calls.append((commit, requested_path))
        assert requested_path == path
        return {capture.BEFORE_COMMIT: before, capture.AFTER_COMMIT: after}[commit]

    revision = capture.capture(read)
    assert calls == [(capture.BEFORE_COMMIT, path), (capture.AFTER_COMMIT, path)]
    assert _before_revision(revision, path, after) == before
    assert revision[path]['source']['derivation'] == 'exact Git blob'


def test_capture_rejects_historical_bytes_that_disagree_with_the_existing_pin(monkeypatch):
    monkeypatch.setattr(capture, 'PATHS', ('sample.gd',))
    monkeypatch.setattr(capture, 'pinned_preimages',
        lambda: {'sample.gd': capture.identity(b'accepted old input\n')})
    with pytest.raises(ValueError, match='Historical preimage differs from existing pin'):
        capture.capture(lambda commit, path: b'unrelated historical bytes\n')


@pytest.mark.parametrize('raw', [b'extends Node\n',
    b'"rename_report_missing": "x",\n' * 3])
def test_synthetic_locale_preimage_refuses_missing_or_ambiguous_edits(raw):
    with pytest.raises(ValueError, match='Historical locale additions are ambiguous'):
        capture.before_rename_report('editor/native/agent_locale.gd', raw)


@pytest.mark.parametrize('raw', [b'extends Node\n',
    b'static func _request_rename_report():\n' * 2])
def test_synthetic_part2_preimage_refuses_missing_or_ambiguous_edits(raw):
    with pytest.raises(ValueError, match='Historical source interval is ambiguous'):
        capture.before_rename_report('editor/native/agent_panel_part2.gd', raw)
