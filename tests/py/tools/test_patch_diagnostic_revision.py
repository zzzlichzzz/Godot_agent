"""The new outer proof accepts only its exact reviewed bytes and preimage."""
from hashlib import sha256
from pathlib import Path

import pytest

from tests.py import patch_diagnostic_revision as revision
from tests.py.mcp_release_revision import before_mcp_release
from tests.py.release_0121_revision import before_0121


ROOT = Path(__file__).resolve().parents[3]


def test_exact_diagnostic_source_reverses_to_the_unchanged_a2_pin():
    raw = (ROOT / revision.PATH).read_bytes()
    previous = revision.before_patch_diagnostics(revision.PATH, raw)
    assert (len(previous), sha256(previous).hexdigest()) == revision.BEFORE
    assert before_mcp_release(revision.PATH, previous) == previous
    restored = previous
    for current, historical in revision.REVERSE:
        historical, current = historical.encode('utf-8'), current.encode('utf-8')
        assert restored.count(historical) == 1
        restored = restored.replace(historical, current, 1)
    assert restored == before_0121(revision.PATH, raw)


@pytest.mark.parametrize('old,new', [
    (b'if count != 1:', b'if count == 0:'),
    (b'if count is None:', b'count += 1\n            if count is None:'),
    (b'allow_addons=False', b'allow_addons=True'),
    (b'count, "path": path', b'count, "path": operation["search"]'),
    (b'    def __init__', b'    def __wrong__'),
    (b'\n', b'\r\n'),
])
def test_unreviewed_source_change_is_not_a_diagnostic_revision(old, new):
    raw = (ROOT / revision.PATH).read_bytes()
    assert old in raw and old != new
    with pytest.raises(ValueError, match='endpoint'):
        revision.before_patch_diagnostics(revision.PATH, raw.replace(old, new))


def test_unknown_source_is_never_normalized():
    raw = b'unchanged\r\n'
    assert revision.before_patch_diagnostics('other.py', raw) is raw
