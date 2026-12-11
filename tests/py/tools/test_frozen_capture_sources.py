"""Capture reproducibility must not depend on ancestry in a shallow checkout."""
from importlib import import_module
import subprocess

import pytest


@pytest.mark.parametrize('module,name,args', [
    ('panel_tf.test_responsiveness_inputs',
     'test_capture_is_reproducible_from_frozen_git_and_independent_reference', ()),
    ('panel_tf.test_responsiveness_inputs',
     'test_server_launch_capture_is_reproducible_from_frozen_git_and_independent_reference', ()),
    ('panel_tf.test_release_workflow_inputs',
     'test_capture_is_reproducible_from_the_pinned_independent_reference', ()),
    ('panel_tf.test_update_source_inputs',
     'test_capture_reproduces_the_exact_independent_updater_facts', ()),
    ('browser.test_reference_inputs',
     'test_capture_reproduces_the_exact_proof_or_refuses_other_endpoints', (None,)),
])
def test_captures_need_no_git_checkout(monkeypatch, module, name, args):
    capture = getattr(import_module('tests.py.'+module), name)
    def no_history(*_args, **_kwargs):
        raise AssertionError('Historical Git objects are unavailable in a depth-one checkout')
    monkeypatch.setattr(subprocess, 'check_output', no_history)
    capture(*args)


@pytest.mark.parametrize('commit,path', [
    ('main', 'python/substrate/scene/scene_deps.py'),
    ('1191f893685708db0c8d7ec7f9deab0b3403f2bd', '../outside.gd'),
    ('1191f893685708db0c8d7ec7f9deab0b3403f2bd', 'editor/native/agent_updater.gd'),
])
def test_reader_refuses_undeclared_commits_and_paths(commit, path):
    from tests.py.frozen_capture_sources import read_source
    with pytest.raises(ValueError, match='outside the frozen capture set'):
        read_source(commit, path)


def test_changed_reference_cannot_be_executed_or_accepted(monkeypatch):
    from pathlib import Path
    from tests.py.frozen_capture_sources import read_source, REFERENCE, REFERENCE_PATH
    original = Path.read_bytes
    def changed(path):
        raw = original(path)
        return raw+b'\n' if path.as_posix().endswith('/python/substrate/scene/scene_deps.py') else raw
    monkeypatch.setattr(Path, 'read_bytes', changed)
    with pytest.raises(ValueError, match='differs from frozen pin'):
        read_source(REFERENCE, REFERENCE_PATH)
