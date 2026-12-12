"""Reconstruct exact pre-composer inputs without changing historical pins."""
import hashlib
from pathlib import Path

import pytest

from .source_inputs import INPUT_HINT, _before_revision, before_input_hint, before_permanent_live_input


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('path', INPUT_HINT)
def test_input_hint_preimage_and_drift_refusal(path):
    current = (ROOT / path).read_bytes()
    previous = before_input_hint(path, current)
    assert previous != current
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == INPUT_HINT[path]['before']
    # Exercise INPUT_HINT's own exact input, not the later MCP endpoint proof.
    intermediate = before_permanent_live_input(path, current)
    for raw in [intermediate + b'\n', intermediate[:-1], intermediate.replace(b'\t', b' ', 1)]:
        with pytest.raises(ValueError, match='Unexpected source input'):
            _before_revision(INPUT_HINT, path, raw)
    broken = {path: dict(INPUT_HINT[path], before=[0, '0' * 64])}
    with pytest.raises(ValueError, match='Unexpected source preimage'):
        _before_revision(broken, path, intermediate)
