"""Release fixes must preserve, not replace, the earlier source proof chain."""
import copy
import json
from pathlib import Path

import pytest

from tests.py.frozen_capture_sources import read_source
from .source_inputs import (RELEASE_WORKFLOW, SOURCE_REVISIONS, _before_revision, before_d128,
                            before_release_workflow, before_updater)
from tools import capture_release_workflow_inputs as capture_tool


ROOT = Path(__file__).resolve().parents[3]
BASE = '1191f893685708db0c8d7ec7f9deab0b3403f2bd'
PATHS = ('editor/core/structural_overlay.gd', 'editor/native/agent_panel_part2.gd')


@pytest.mark.parametrize('path', PATHS)
def test_release_sources_reach_the_unchanged_preimage_chain(path):
    original = read_source(BASE, path)
    assert before_release_workflow(path, (ROOT/path).read_bytes()) == original
    expected = original
    for revision in reversed(SOURCE_REVISIONS[:SOURCE_REVISIONS.index(RELEASE_WORKFLOW)]):
        expected = _before_revision(revision, path, expected)
    assert before_d128(path, (ROOT/path).read_bytes()) == expected


@pytest.mark.parametrize('path', PATHS)
@pytest.mark.parametrize('mutation', ['extra', 'newline', 'hunk', 'preimage'])
def test_outer_revision_rejects_any_unproved_bytes(path, mutation):
    raw = before_updater(path, (ROOT/path).read_bytes())
    spec = copy.deepcopy(RELEASE_WORKFLOW)
    if mutation == 'extra':
        raw += b'# unrelated\n'
    elif mutation == 'newline':
        raw = raw.replace(b'\n', b'\r\n')
    elif mutation == 'hunk':
        spec[path]['reverse'][0][2] += '# unrelated\n'
    else:
        spec[path]['before'][1] = '0'*64
    with pytest.raises(ValueError):
        _before_revision(spec, path, raw)


def test_capture_is_reproducible_from_the_pinned_independent_reference():
    revisions, manifest = capture_tool.capture(read_source, lambda path: before_updater(path, (ROOT/path).read_bytes()))
    assert revisions == RELEASE_WORKFLOW
    assert manifest == json.loads((ROOT/'fixtures/corpus/scene_model/release_workflow_script_facts/manifest.json').read_bytes())
    assert {f['path'] for f in manifest['script_facts']} == {*PATHS, capture_tool.ADDED}


@pytest.mark.parametrize('which', ['baseline', 'reference'])
def test_capture_rejects_a_different_preimage_or_reference(which):
    def read_git(commit, path):
        raw = read_source(commit, path)
        return raw+b'\n' if (commit == BASE) == (which == 'baseline') else raw
    with pytest.raises(ValueError):
        capture_tool.capture(read_git, lambda path: before_updater(path, (ROOT/path).read_bytes()))
