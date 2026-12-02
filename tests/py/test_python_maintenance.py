"""Historical source proofs are exact, reversible and Git-free at test time."""
from copy import deepcopy
import hashlib

import pytest

from tests.py import python_maintenance as proof


@pytest.mark.parametrize('path', proof.REVISIONS)
def test_python_maintenance_restores_the_existing_preimage(path):
    current = (proof.ROOT / path).read_bytes()
    previous = proof.before_maintenance(path, current)
    spec = proof.REVISIONS[path]
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == spec['before']
    assert spec['source']['derivation'].startswith('exact Git blobs')


@pytest.mark.parametrize('path', proof.REVISIONS)
@pytest.mark.parametrize('mutation', ('append', 'same-size', 'newlines'))
def test_python_maintenance_refuses_unreviewed_source(path, mutation):
    current = (proof.ROOT / path).read_bytes()
    if mutation == 'append':
        changed = current + b'\n'
    elif mutation == 'same-size':
        changed = bytes([current[0] ^ 1]) + current[1:]
    else:
        changed = current.replace(b'\r\n', b'\n') if b'\r\n' in current else current.replace(b'\n', b'\r\n')
    assert changed != current
    with pytest.raises(ValueError, match='endpoint'):
        proof.before_maintenance(path, changed)


@pytest.mark.parametrize('path', proof.REVISIONS)
@pytest.mark.parametrize('mutation', ('reverse', 'preimage'))
def test_python_maintenance_refuses_corrupt_proof(path, mutation, monkeypatch):
    revisions = deepcopy(proof.REVISIONS)
    if mutation == 'reverse':
        revisions[path]['reverse'][0][2] += '# unauthorized\n'
    else:
        revisions[path]['before'][1] = '0' * 64
    monkeypatch.setattr(proof, 'REVISIONS', revisions)
    with pytest.raises(ValueError, match='preimage'):
        proof.before_maintenance(path, (proof.ROOT / path).read_bytes())


def test_unrelated_python_source_is_not_rewritten():
    raw = b'unchanged\r\n'
    assert proof.before_maintenance('unrelated.py', raw) is raw
