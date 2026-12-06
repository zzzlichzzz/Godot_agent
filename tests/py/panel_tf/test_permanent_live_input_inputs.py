"""Reverse only the reviewed permanent-live-input edit; keep historical pins."""
import hashlib
from pathlib import Path

import pytest

from .source_inputs import PERMANENT_LIVE_INPUT, _before_revision, before_api_cache_wire, before_permanent_live_input


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('path', PERMANENT_LIVE_INPUT)
def test_permanent_live_input_restores_exact_preimage_and_refuses_drift(path):
    current = (ROOT / path).read_bytes()
    previous = before_permanent_live_input(path, current)
    assert previous != current
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == PERMANENT_LIVE_INPUT[path]['before']
    for raw in (current + b'\n', current[:-1], b'#' + current[1:]):
        with pytest.raises(ValueError, match='Unexpected source input'):
            before_permanent_live_input(path, raw)
    broken = {path: dict(PERMANENT_LIVE_INPUT[path], before=[0, '0' * 64])}
    # Test the preimage guard on this revision's own exact input, not bytes
    # belonging to the later API-cache/responsiveness layers.
    endpoint = before_api_cache_wire(path, current)
    assert [len(endpoint), hashlib.sha256(endpoint).hexdigest()] == PERMANENT_LIVE_INPUT[path]['after']
    with pytest.raises(ValueError, match='Unexpected source preimage'):
        _before_revision(broken, path, endpoint)
