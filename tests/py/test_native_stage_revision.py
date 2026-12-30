"""Prove all four source endpoints, including the historical mixed line endings."""
from copy import deepcopy
from hashlib import sha256

import pytest

from tools import native_stage_revision as proof


@pytest.mark.parametrize('path', proof.MODULARITY)
def test_stage_split_preserves_exact_preimage_and_rejects_mutations(path, monkeypatch):
    raw = (proof.ROOT / path).read_bytes()
    before = proof.before_modularity(path, raw)
    if path.endswith(('file_refactor.py', 'parser_base.py')):
        assert [len(before), sha256(before).hexdigest()] == proof.REVISIONS['stages'][path]['after']
        if path.endswith('parser_base.py'):
            assert raw.count(b'\n') - raw.count(b'\r\n') == before.count(b'\n') - before.count(b'\r\n') == 666
    else:
        assert path.endswith('/api_backend.py')
        assert raw.count(b'\n') - raw.count(b'\r\n') == before.count(b'\n') - before.count(b'\r\n') == 44
    for bad in (raw + b' ', b'!' + raw[1:], raw.replace(b'\n', b'\r\n', 1), before):
        with pytest.raises(ValueError, match='endpoint'):
            proof.before_modularity(path, bad)
    damaged = deepcopy(proof.MODULARITY)
    damaged[path]['reverse'][0][2] += '# unrelated bytes\n'
    monkeypatch.setattr(proof, 'MODULARITY', damaged)
    with pytest.raises(ValueError, match='preimage'):
        proof.before_modularity(path, raw)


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
