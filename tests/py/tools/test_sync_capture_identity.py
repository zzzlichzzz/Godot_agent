"""The captured leaf-case completion proof depends on pre-apply file identity."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('shared', [False, True])
def test_completion_uses_preapply_identity_not_record_name(shared):
    from tools.probe import _sync_capture_completed
    calls = []
    def same_file(old, new):
        calls.append((old, new))
        return shared
    record = {'id': 'sync-leaf-case', 'input': {
        'old_path': 'res://src/a.gd', 'new_path': 'res://src/A.gd',
        'is_directory': False}}
    assert _sync_capture_completed(record, SimpleNamespace(same_file=same_file)) is shared
    assert calls == [('src/a.gd', 'src/A.gd')]


def test_real_capture_identity_obeys_native_filesystem(tmp_path):
    from tools.probe import _sync_capture_completed, file_refactor_context
    record = json.loads((ROOT/'fixtures/corpus/editing/file_refactor/cases/sync-leaf-case.json').read_text('utf-8'))
    (tmp_path/'src').mkdir()
    (tmp_path/'src/A.gd').write_bytes(b'extends Node\r\n')
    _agent, _ctx, ports = file_refactor_context(tmp_path, tmp_path/'state')
    assert _sync_capture_completed(record, ports['writer']) is (os.name == 'nt')
    assert sorted(path.name for path in (tmp_path/'src').iterdir()) == ['A.gd']
    assert (tmp_path/'src/A.gd').read_bytes() == b'extends Node\r\n'


def test_other_capture_does_not_query_alias_identity():
    from tools.probe import _sync_capture_completed
    def forbidden(*_args):
        raise AssertionError('foreign record queried')
    assert _sync_capture_completed({'id': 'sync-other'}, SimpleNamespace(same_file=forbidden)) is False


def test_unreadable_identity_is_not_assumed_complete():
    from tools.probe import _sync_capture_completed
    def denied(*_args):
        raise PermissionError('metadata denied')
    record = {'id': 'sync-leaf-case', 'input': {
        'old_path': 'res://src/a.gd', 'new_path': 'res://src/A.gd'}}
    with pytest.raises(PermissionError, match='metadata denied'):
        _sync_capture_completed(record, SimpleNamespace(same_file=denied))


@pytest.mark.parametrize('completed', [False, True])
def test_expected_receipt_and_count_use_explicit_preapply_proof(completed):
    from tools.snapshot_diff import file_refactor_expected
    record = json.loads((ROOT/'fixtures/corpus/editing/file_refactor/cases/sync-leaf-case.json').read_text('utf-8'))
    expected = file_refactor_expected(record, capture_facts={'completed_alias': completed})
    assert expected['result']['anchor_already_completed'] is completed
    assert expected['result']['file_count'] == (1 if completed else 2)


@pytest.mark.parametrize('facts', [None, {}, {'completed_alias': 1}, {'completed_alias': 'true'}])
def test_expected_leaf_case_refuses_missing_preapply_proof(facts):
    from tools.snapshot_diff import file_refactor_expected
    record = json.loads((ROOT/'fixtures/corpus/editing/file_refactor/cases/sync-leaf-case.json').read_text('utf-8'))
    with pytest.raises(ValueError, match='pre-apply'):
        file_refactor_expected(record, capture_facts=facts)


def test_real_sync_freezes_identity_before_the_entrypoint(monkeypatch):
    from tools import probe, snapshot_diff
    from python.modules.editing.file_refactor.module import MODULE
    record = json.loads((ROOT/'fixtures/corpus/editing/file_refactor/cases/sync-leaf-case.json').read_text('utf-8'))
    facts, order = {}, []
    original_identity = probe._sync_capture_completed
    original_sync = MODULE.entrypoints['sync']
    def identity(*args):
        order.append('identity')
        return original_identity(*args)
    def sync(*args):
        order.append('sync')
        assert type(facts.get('completed_alias')) is bool
        return original_sync(*args)
    monkeypatch.setattr(probe, '_sync_capture_completed', identity)
    monkeypatch.setitem(MODULE.entrypoints, 'sync', sync)
    answer = snapshot_diff.file_refactor_answer(record, capture_facts=facts)
    assert answer == snapshot_diff.file_refactor_expected(record, capture_facts=facts)
    assert order == ['identity', 'sync']
