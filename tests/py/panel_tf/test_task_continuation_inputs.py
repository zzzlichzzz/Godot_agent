"""Independent current continuation facts and exact reversible historical inputs."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from python.formats import gdscript
from .source_inputs import TASK_CONTINUATION, before_task_continuation
from tools.capture_task_continuation_inputs import capture


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = json.loads((ROOT/
    'fixtures/corpus/scene_model/task_continuation_script_facts/manifest.json').read_bytes())


def read_git(commit, path):
    return subprocess.check_output(['git', 'show', commit+':'+path], cwd=ROOT)


def test_continuation_capture_is_reproducible_from_frozen_git():
    revision, manifest = capture(read_git, lambda path: (ROOT/path).read_bytes())
    assert revision == TASK_CONTINUATION
    assert manifest == MANIFEST


@pytest.mark.parametrize('fact', MANIFEST['script_facts'], ids=lambda fact: fact['path'])
def test_continuation_facts_match_independent_reference(fact):
    raw = (ROOT/fact['path']).read_bytes()
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == [fact['bytes'], fact['sha256']]
    assert (raw.count(b'\n'), raw.count(b'\r\n')) == (fact['LF'], fact['CRLF'])
    text = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    assert gdscript.handlers(text) == fact['handlers']
    assert sorted(gdscript.custom_signals(text)) == fact['custom_signals']
    assert {name: gdscript.method_connected(text, name) for name in fact['connected']} == fact['connected']
    spec = TASK_CONTINUATION[fact['path']]
    assert before_task_continuation(fact['path'], raw) == read_git(spec['before_commit'], fact['path'])


@pytest.mark.parametrize('path', TASK_CONTINUATION)
@pytest.mark.parametrize('mutation', ['append', 'same-size', 'newline', 'reverse', 'preimage'])
def test_continuation_proof_rejects_unreviewed_changes(path, mutation, monkeypatch):
    raw = (ROOT/path).read_bytes()
    spec = copy.deepcopy(TASK_CONTINUATION[path])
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
    monkeypatch.setitem(TASK_CONTINUATION, path, spec)
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        before_task_continuation(path, raw)


@pytest.mark.parametrize('source', ['current', 'before', 'after'])
def test_capture_rejects_source_drift(source):
    from tools.capture_task_continuation_inputs import BASE, CHANGE
    def frozen(commit, path):
        raw = read_git(commit, path)
        return raw + (b'X' if (source == 'before' and commit == BASE) or
                      (source == 'after' and commit == CHANGE) else b'')
    with pytest.raises(ValueError, match='differs'):
        capture(frozen, lambda path: (ROOT/path).read_bytes() + (b'X' if source == 'current' else b''))
