"""The runtime fix may not erase or loosen any historical bootstrap proof."""
import hashlib
from pathlib import Path

import pytest

from tests.py import frozen_policy_revision as revision
from tests.py.overlay_interface_revision import before_overlay_interface
from tests.py.mcp_release_revision import before_mcp_release

ROOT = Path(__file__).resolve().parents[3]


def test_bootstrap_change_reverses_to_unchanged_pinned_preimage():
    current = before_overlay_interface(revision.PATH, before_mcp_release(revision.PATH, (ROOT/revision.PATH).read_bytes()))
    previous = revision.before_frozen_policy(revision.PATH, current)
    assert (len(previous), hashlib.sha256(previous).hexdigest()) == revision.BEFORE
    assert previous.count(b'\r\n') == current.count(b'\r\n') == 0
    assert previous.replace(revision.PREVIOUS, revision.CURRENT).replace(
        b'    root = resolve_project_root(project_root)\n',
        revision.IMPORT+b'    root = resolve_project_root(project_root)\n') == current


@pytest.mark.parametrize('damage', ['binding', 'import', 'payload', 'newline', 'previous'])
def test_unreviewed_source_is_rejected(damage):
    raw = before_overlay_interface(revision.PATH, before_mcp_release(revision.PATH, (ROOT/revision.PATH).read_bytes()))
    raw = {'binding': lambda: raw.replace(revision.CURRENT, revision.PREVIOUS),
           'import': lambda: raw.replace(revision.IMPORT, b''),
           'payload': lambda: raw.replace(b'allow_addons=False', b'allow_addons=True'),
           'newline': lambda: raw.replace(b'\n', b'\r\n'),
           'previous': lambda: revision.before_frozen_policy(revision.PATH, raw)}[damage]()
    with pytest.raises(ValueError, match='endpoint'):
        revision.before_frozen_policy(revision.PATH, raw)


def test_unrelated_source_is_unchanged():
    raw = b'no normalization\r\n'
    assert revision.before_frozen_policy('unrelated.py', raw) is raw
