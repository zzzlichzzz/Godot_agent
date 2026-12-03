"""The API transfer edit reconstructs its exact prior native input."""
import hashlib
from pathlib import Path

import pytest

from .source_inputs import API_CACHE_WIRE, LOADING_NOTICE, _before_revision, before_api_cache_wire, before_responsiveness

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('path', API_CACHE_WIRE)
def test_api_cache_wire_restores_preimage_and_refuses_drift(path):
    current = (ROOT / path).read_bytes()
    previous = before_api_cache_wire(path, current)
    assert previous != current
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == API_CACHE_WIRE[path]['before']
    for raw in (current + b'\n', current[:-1], b'#' + current[1:]):
        with pytest.raises(ValueError, match='Unexpected source input'):
            before_api_cache_wire(path, raw)
    broken = {path: dict(API_CACHE_WIRE[path], before=[0, '0' * 64])}
    with pytest.raises(ValueError, match='Unexpected source preimage'):
        _before_revision(broken, path, _before_revision(LOADING_NOTICE, path, before_responsiveness(path, current)))
