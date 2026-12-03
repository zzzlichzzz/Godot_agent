"""Prove visual-only source revisions against da5139a without rebinding frozen assets."""
from pathlib import Path
import re

import pytest

from python.formats import gdscript

from .source_inputs import SECONDARY_SURFACES, _before_revision, before_input_hint, before_responsiveness


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('path', SECONDARY_SURFACES)
def test_secondary_surface_preimage_and_drift_refusal(path):
    current = before_input_hint(path, (ROOT / path).read_bytes())
    previous = _before_revision(SECONDARY_SURFACES, path, current)
    assert previous != current
    for raw in [current + b'\n', current[:-1], current.replace(b'\t', b' ', 1)]:
        with pytest.raises(ValueError, match='Unexpected source input'):
            _before_revision(SECONDARY_SURFACES, path, raw)
    broken = {path: dict(SECONDARY_SURFACES[path], before=[0, '0' * 64])}
    with pytest.raises(ValueError, match='Unexpected source preimage'):
        _before_revision(broken, path, current)


@pytest.mark.parametrize('path', SECONDARY_SURFACES)
def test_secondary_surface_handler_signal_and_connection_facts_unchanged(path):
    current = before_input_hint(path, (ROOT / path).read_bytes())
    previous = _before_revision(SECONDARY_SURFACES, path, current)
    normalize = lambda raw: raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    before, after = normalize(previous), normalize(current)
    handlers = gdscript.handlers(before)
    assert gdscript.handlers(after) == handlers
    assert sorted(gdscript.custom_signals(after)) == sorted(gdscript.custom_signals(before))
    for method in handlers:
        assert gdscript.method_connected(after, method) == gdscript.method_connected(before, method)


def test_secondary_updater_os_calls_and_arguments_unchanged():
    path = 'editor/native/agent_updater.gd'
    current = before_responsiveness(path, (ROOT / path).read_bytes())
    previous = _before_revision(SECONDARY_SURFACES, path, current)
    sites = lambda raw: [line for line in raw.splitlines()
                         if re.search(rb'\bOS\.(?:execute|create_process|shell_open|kill)\b', line)]
    assert len(sites(previous)) == 3
    assert sites(current) == sites(previous)
