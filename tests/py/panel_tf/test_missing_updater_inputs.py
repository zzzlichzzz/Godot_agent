"""Independent updater facts and an exact guard-only historical source overlay."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from python.formats import gdscript
from .source_inputs import MISSING_UPDATER, before_missing_updater
from tools.capture_missing_updater_inputs import BASE, CHANGE, PATH, capture


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = json.loads((ROOT/
    'fixtures/corpus/scene_model/missing_updater_script_facts/manifest.json').read_bytes())


def read_git(commit, path):
    return subprocess.check_output(['git', 'show', commit+':'+path], cwd=ROOT)


def test_missing_updater_capture_reproduces_reviewed_frozen_composition():
    revision, manifest = capture(read_git, lambda path: (ROOT/path).read_bytes())
    assert revision == MISSING_UPDATER
    assert manifest == MANIFEST


@pytest.mark.parametrize('fact', MANIFEST['script_facts'], ids=lambda fact: fact['path'])
def test_missing_updater_facts_and_reverse_match_independent_reference(fact):
    raw = (ROOT/fact['path']).read_bytes()
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == [fact['bytes'], fact['sha256']]
    assert (raw.count(b'\n'), raw.count(b'\r\n')) == (fact['LF'], fact['CRLF'])
    text = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    assert gdscript.handlers(text) == fact['handlers']
    assert sorted(gdscript.custom_signals(text)) == fact['custom_signals']
    assert {name: gdscript.method_connected(text, name) for name in fact['connected']} == fact['connected']
    assert before_missing_updater(fact['path'], raw) == read_git(BASE, fact['path'])


@pytest.mark.parametrize('mutation', ['append', 'same-size', 'newline', 'reverse', 'preimage'])
def test_missing_updater_proof_rejects_unreviewed_changes(mutation, monkeypatch):
    raw = (ROOT/PATH).read_bytes()
    spec = copy.deepcopy(MISSING_UPDATER[PATH])
    if mutation == 'append':
        raw += b'X'
    elif mutation == 'same-size':
        raw = bytes([raw[0] ^ 1]) + raw[1:]
    elif mutation == 'newline':
        raw = raw.replace(b'\n', b'\r\n', 1)
    elif mutation == 'reverse':
        spec['reverse'][0][2] += 'X'
    else:
        spec['before'][1] = '0'*64
    monkeypatch.setitem(MISSING_UPDATER, PATH, spec)
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        before_missing_updater(PATH, raw)


@pytest.mark.parametrize('source', ['current', 'before', 'development'])
def test_missing_updater_capture_rejects_source_drift(source):
    def frozen(commit, path):
        raw = read_git(commit, path)
        return raw + (b'X' if (source == 'before' and commit == BASE) or
                      (source == 'development' and commit == CHANGE) else b'')
    with pytest.raises(ValueError, match='differs'):
        capture(frozen, lambda path: (ROOT/path).read_bytes() + (b'X' if source == 'current' else b''))
