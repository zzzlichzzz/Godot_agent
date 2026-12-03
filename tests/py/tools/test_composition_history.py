"""New capture tests must not invalidate or weaken the historical byte proof."""
import hashlib
from pathlib import Path

import pytest

from tests.py import composition_revision as history


RESOURCE = 'tests/py/integration/test_resource_ops.py'
ROOT = Path(__file__).resolve().parents[3]


def test_resource_extension_reconstructs_the_unchanged_d130_endpoint():
    current = (ROOT / RESOURCE).read_bytes()
    previous = history.before_capture_extension(RESOURCE, current)
    assert len(previous) == 2772
    assert hashlib.sha256(previous).hexdigest() == 'f54369c808f08961679daf3639e303348f256cf6864c3112efa918da0657fbef'
    assert b'def test_native_client(record):' in previous
    assert b'def test_captured_case_alias_preserves_fixture_identity' not in previous
    original = history.before_d130(RESOURCE)
    assert len(original) == 2770
    assert hashlib.sha256(original).hexdigest() == '03ce87950c01be2e6f967c8d061afe3e078a3d69b5bda982e37c0678f48c1dc7'


@pytest.mark.parametrize('old,new', [
    (b'assert MODULE.provides_tools == ()', b'assert MODULE.provides_tools != ()'),
    (b'conflicting file', b'changed capture test'),
])
def test_resource_extension_rejects_unreviewed_old_or_new_source(old, new):
    current = (ROOT / RESOURCE).read_bytes()
    assert current.count(old) == 1
    with pytest.raises(ValueError, match='Unreviewed capture-test source endpoint'):
        history.before_capture_extension(RESOURCE, current.replace(old, new, 1))


def test_capture_extension_does_not_filter_other_sources():
    raw = b'otherwise arbitrary source\r\nwith exact bytes\n'
    assert history.before_capture_extension('tests/py/integration/other.py', raw) == raw
