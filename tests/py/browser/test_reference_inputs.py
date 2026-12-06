"""Historical native parser acceptance survives only the exact reviewed patch."""
from copy import deepcopy
import hashlib
import json

import pytest

from tests.py.browser import reference_inputs as proof
from tests.py.frozen_capture_sources import read_source
from tests.py.python_maintenance import before_maintenance
from tools import capture_attached_reference_inputs as capture_tool


PATH = capture_tool.PATH


def test_reference_body_revision_restores_unchanged_native_bytes_and_manifest():
    current = (proof.ROOT/PATH).read_bytes()
    original = read_source(capture_tool.BASE, PATH)
    assert proof.before_attached_reference(PATH, current) == original
    assert before_maintenance(PATH, current) == original
    pin = json.loads((proof.ROOT/'fixtures/corpus/browser/runtime/manifest.json').read_bytes())['native_pins']['parser_base']
    assert [len(original), hashlib.sha256(original).hexdigest()] == [pin['bytes'], pin['sha256']]
    assert [original.count(b'\n'), original.count(b'\r\n')] == [pin['LF'], pin['CRLF']]


@pytest.mark.parametrize('mutation', ['extra', 'same-size', 'newline', 'hunk', 'preimage'])
def test_reference_body_revision_refuses_unproved_changes(monkeypatch, mutation):
    raw = (proof.ROOT/PATH).read_bytes()
    revisions = deepcopy(proof.REVISIONS)
    if mutation == 'extra':
        raw += b'\n'
    elif mutation == 'same-size':
        raw = bytes([raw[0] ^ 1])+raw[1:]
    elif mutation == 'newline':
        raw = raw.replace(b'\r\n', b'\n')
    elif mutation == 'hunk':
        revisions[PATH]['reverse'][0][2] += '# foreign\n'
    else:
        revisions[PATH]['before'][1] = '0'*64
    monkeypatch.setattr(proof, 'REVISIONS', revisions)
    with pytest.raises(ValueError):
        proof.before_attached_reference(PATH, raw)


@pytest.mark.parametrize('corrupt', [None, 'baseline', 'current'])
def test_capture_reproduces_the_exact_proof_or_refuses_other_endpoints(corrupt):
    def read_git(commit, path):
        raw = read_source(commit, path)
        return raw+b'\n' if corrupt == 'baseline' else raw
    def read_current(path):
        raw = (proof.ROOT/path).read_bytes()
        return raw+b'\n' if corrupt == 'current' else raw
    if corrupt:
        with pytest.raises(ValueError):
            capture_tool.capture(read_git, read_current)
    else:
        assert capture_tool.capture(read_git, read_current) == proof.REVISIONS
