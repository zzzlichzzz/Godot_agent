"""Prove all four source endpoints, including the historical mixed line endings."""
from copy import deepcopy
from hashlib import sha256

import pytest

from tools import native_stage_revision as proof


@pytest.mark.parametrize('path', proof.REVISIONS['stages'])
def test_stage_preimage_and_unreviewed_edits(path, monkeypatch):
    current = (proof.ROOT / path).read_bytes()
    previous = proof.before_stages(path, current)
    assert [len(previous), sha256(previous).hexdigest()] == proof.REVISIONS['stages'][path]['before']
    for mutation in (current + b'\n', bytes([current[0] ^ 1]) + current[1:]):
        with pytest.raises(ValueError, match='endpoint'):
            proof.before_stages(path, mutation)
    revisions = deepcopy(proof.REVISIONS)
    revisions['stages'][path]['reverse'][0][2] += '# foreign edit\n'
    monkeypatch.setattr(proof, 'REVISIONS', revisions)
    with pytest.raises(ValueError, match='preimage'):
        proof.before_stages(path, current)


def test_a2_requires_both_reviewed_steps(monkeypatch):
    path, = proof.REVISIONS['transfers']
    current = (proof.ROOT / path).read_bytes()
    with pytest.raises(ValueError, match='endpoint'):
        proof.before_file_transfers(path, proof.before_stages(path, current))
    revisions = deepcopy(proof.REVISIONS)
    revisions['transfers'][path]['reverse'][0][2] += '\n'
    monkeypatch.setattr(proof, 'REVISIONS', revisions)
    with pytest.raises(ValueError, match='preimage'):
        proof.before_file_transfers(path, current)
