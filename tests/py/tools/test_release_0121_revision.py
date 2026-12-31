"""New outer proofs reach the unchanged independently recorded inner endpoints."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from tests.py import release_0121_revision as revision
from tests.py.mcp_release_revision import DIAGNOSTICS, REVISIONS as MCP
from tests.py.patch_diagnostic_revision import AFTER as PATCH_DIAGNOSTICS
from tests.py.panel_tf.source_inputs import OVERLAY_TREE


ROOT = Path(__file__).resolve().parents[3]
RESOURCE_FACT = next(fact for fact in json.loads((ROOT / 'fixtures/corpus/scene_model/t1_script_facts/manifest.json')
                                                 .read_bytes())['script_facts'] if fact['path'] == revision.RESOURCE)
INNER = {revision.SCENE: MCP[revision.SCENE]['after'],
         revision.BOOTSTRAP: DIAGNOSTICS[revision.BOOTSTRAP]['after'],
         revision.SPATIAL: MCP[revision.SPATIAL]['after'],
         revision.RESOURCE: [RESOURCE_FACT['bytes'], RESOURCE_FACT['sha256']],
         revision.TRANSACTION: list(PATCH_DIAGNOSTICS),
         revision.OVERLAY: OVERLAY_TREE[revision.OVERLAY]['after']}


@pytest.mark.parametrize('path', INNER)
def test_current_release_reaches_unchanged_inner_endpoint_without_git(path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Historical reconstruction must not invoke a process')
    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'check_output', forbidden)
    raw = revision.before_0121(path, (ROOT / path).read_bytes())
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == INNER[path]


@pytest.mark.parametrize('path', INNER)
@pytest.mark.parametrize('mutation', ['extra', 'same-size', 'newline', 'hunk', 'preimage', 'old'])
def test_outer_release_proof_refuses_unreviewed_bytes_and_damaged_steps(path, mutation, monkeypatch):
    raw = (ROOT / path).read_bytes()
    spec = copy.deepcopy(revision.REVISIONS[path])
    if mutation == 'extra': raw += b'# unreviewed\n'
    elif mutation == 'same-size': raw = bytes([raw[0] ^ 1]) + raw[1:]
    elif mutation == 'newline': raw = raw.replace(b'\n', b'\r\n', 1)
    elif mutation == 'hunk': spec['reverse'][0][2] += '# unreviewed\n'
    elif mutation == 'preimage': spec['before'][1] = '0' * 64
    else: raw = revision.before_0121(path, raw)
    monkeypatch.setitem(revision.REVISIONS, path, spec)
    with pytest.raises(ValueError, match='endpoint|preimage'):
        revision.before_0121(path, raw)


def test_other_sources_are_never_normalized():
    raw = b'untouched\r\n'
    assert revision.before_0121('other.py', raw) is raw


OUTER = [(revision.SCENE, revision.SCENE_PLAN), (revision.TRANSACTION, revision.CSHARP_PATCH),
         (revision.BOOTSTRAP, revision.CSHARP_PATCH), (revision.BOOTSTRAP, revision.COMPOSITION),
         (revision.BOOTSTRAP, revision.EDITOR_CONTEXT)]


def endpoint(path, revisions):
    raw = (ROOT / path).read_bytes()
    if revisions is not revision.EDITOR_CONTEXT:
        raw = revision._reverse(revision.EDITOR_CONTEXT, path, raw, 'Bad endpoint: ', 'Bad preimage: ')
    if revisions is revision.CSHARP_PATCH:
        return revision._reverse(revision.COMPOSITION, path, raw, 'Bad endpoint: ', 'Bad preimage: ')
    return raw


@pytest.mark.parametrize('path, revisions', OUTER)
def test_outer_revision_reaches_the_existing_release_endpoint(path, revisions):
    raw = endpoint(path, revisions)
    previous = revision._reverse(revisions, path, raw, 'Unreviewed endpoint: ', 'Historical preimage drifted: ')
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == revisions[path]['before']
    inner = revision.CSHARP_PATCH if revisions is revision.COMPOSITION else revision.REVISIONS
    if revisions is revision.EDITOR_CONTEXT:
        inner = revision.COMPOSITION
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == inner[path]['after']


@pytest.mark.parametrize('path, revisions', OUTER)
@pytest.mark.parametrize('mutation', ('endpoint', 'reverse', 'preimage', 'old'))
def test_outer_revision_refuses_drift_and_damaged_reverse_steps(path, revisions, mutation):
    raw = endpoint(path, revisions)
    spec = copy.deepcopy(revisions[path])
    if mutation == 'endpoint':
        raw += b'\n# unrelated\n'
    elif mutation == 'reverse':
        spec['reverse'][0][2] += '# unrelated historical bytes\n'
    elif mutation == 'preimage':
        spec['before'][1] = '0' * 64
    else:
        raw = revision._reverse(revisions, path, raw, 'Unreviewed endpoint: ', 'Historical preimage drifted: ')
    with pytest.raises(ValueError, match='endpoint|preimage'):
        revision._reverse({path: spec}, path, raw, 'Unreviewed endpoint: ', 'Historical preimage drifted: ')


@pytest.mark.parametrize('fact', [RESOURCE_FACT, next(f for f in json.loads((ROOT /
    'fixtures/corpus/scene_model/mcp_release_script_facts/manifest.json').read_bytes())['script_facts']
    if f['path'] == revision.SPATIAL)], ids=lambda f: f['path'])
def test_current_handlers_signals_and_connections_match_the_frozen_facts(fact):
    from python.formats import gdscript

    source = (ROOT / fact['path']).read_text(encoding='utf-8')
    assert gdscript.handlers(source) == fact['handlers']
    assert sorted(gdscript.custom_signals(source)) == fact['custom_signals']
    assert {m: gdscript.method_connected(source, m) for m in fact['connected']} == fact['connected']
