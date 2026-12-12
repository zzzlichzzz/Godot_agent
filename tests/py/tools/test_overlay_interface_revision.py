"""A new explicit binding must preserve every earlier exact bootstrap proof."""
import hashlib
from pathlib import Path

import pytest

from tests.py import overlay_interface_revision as revision
from tests.py.frozen_policy_revision import before_frozen_policy
from tests.py.mcp_release_revision import before_mcp_release

ROOT = Path(__file__).resolve().parents[3]


def test_binding_reverses_exactly_without_loosening_old_pins():
    raw = before_mcp_release(revision.PATH, (ROOT/revision.PATH).read_bytes())
    previous = revision.before_overlay_interface(revision.PATH, raw)
    assert (len(previous), hashlib.sha256(previous).hexdigest()) == revision.BEFORE
    assert before_frozen_policy(revision.PATH, previous)
    restored = previous.replace(b'    from python.substrate.engine.structural_overlay import EngineOverlay\n',
        b'    from python.substrate.engine.structural_overlay import EngineOverlay\n'+revision.IMPORT)
    assert restored.replace(revision.PREVIOUS, revision.CURRENT) == raw


@pytest.mark.parametrize('old,new', [
    (revision.CURRENT, revision.PREVIOUS), (revision.IMPORT, b''),
    (b'allow_addons=False', b'allow_addons=True'), (b'\n', b'\r\n'),
])
def test_foreign_change_is_not_a_reviewed_binding(old, new):
    raw = before_mcp_release(revision.PATH, (ROOT/revision.PATH).read_bytes()).replace(old, new)
    with pytest.raises(ValueError, match='endpoint'):
        revision.before_overlay_interface(revision.PATH, raw)


def test_unrelated_source_is_never_normalized():
    raw = b'untouched\r\n'
    assert revision.before_overlay_interface('other.py', raw) is raw
