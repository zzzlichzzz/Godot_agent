"""New outer proofs reach the unchanged independently recorded inner endpoints."""
import copy
import hashlib
from pathlib import Path
import subprocess

import pytest

from tests.py import release_0121_revision as revision
from tests.py.mcp_release_revision import REVISIONS as MCP
from tests.py.patch_diagnostic_revision import AFTER as PATCH_DIAGNOSTICS
from tests.py.panel_tf.source_inputs import OVERLAY_TREE


ROOT = Path(__file__).resolve().parents[3]
INNER = {revision.SCENE: MCP[revision.SCENE]['after'],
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
