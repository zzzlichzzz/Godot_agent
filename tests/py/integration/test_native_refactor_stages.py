"""Exercise the native planner and verifier directly, independently of public dispatch."""
import sys

import pytest

from tests.py.browser.runtime_cases import references


@pytest.fixture
def native(tmp_path, monkeypatch):
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    with references():
        yield sys.modules['file_refactor']


def test_relint_with_planned_dependency_is_stable(native, tmp_path):
    lint = sys.modules['tscn_lint'].lint_and_fix_tscn
    scene = ('[gd_scene load_steps=7 format=3]\n'
             '[ext_resource type="Script" path="res://actor.gd" id="a"]\n'
             '[node name="Actor" type="Node"]\nscript = ExtResource("a")\n')
    fixed, problems = lint(scene, project_root=str(tmp_path), planned_paths={'res://actor.gd'})
    assert problems == [] and fixed == scene.replace('load_steps=7', 'load_steps=2')
    assert lint(fixed, project_root=str(tmp_path), planned_paths={'res://actor.gd'}) == (fixed, [])
    _, missing = lint(fixed, project_root=str(tmp_path))
    assert any('actor.gd' in issue for issue in missing)


def test_ambiguous_resource_reference_does_not_pick_a_candidate(native):
    lint = sys.modules['tscn_lint'].lint_and_fix_tscn
    scene = ('[gd_scene load_steps=3 format=3]\n'
             '[sub_resource type="Resource" id="one"]\n'
             '[sub_resource type="Resource" id="two"]\n'
             '[node name="Root" type="Node"]\nthing = SubResource("unknown")\n')
    fixed, problems = lint(scene)
    assert 'SubResource("unknown")' in fixed
    assert any('unknown' in issue for issue in problems)
    assert lint(fixed) == (fixed, problems)


@pytest.mark.parametrize('failure', ['stale', 'sync', 'cleanup', 'move', 'commit'])
def test_directory_move_keeps_journal_and_compensation_order(native, tmp_path, monkeypatch, failure):
    root = tmp_path / 'project'
    (root / 'old').mkdir(parents=True)
    (root / 'project.godot').write_bytes(b'config_version=5\n')
    (root / 'old/a.gd').write_bytes(b'extends Node\n')
    (root / 'old/a.gd.uid').write_bytes(b'uid://c08paxs72bwfj\n')
    (root / 'old/b.gd').write_bytes(b'extends Node\n')
    user = root / 'user.gd'
    user.write_bytes(b'extends Node\nconst A = preload("res://old/a.gd")\n')

    def snapshot():
        return {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}

    before = snapshot()
    prepared = native.prepare_directory_relocation(str(root), 'res://old', 'res://new')
    assert snapshot() == before and prepared['reference_count'] >= 1
    events = []
    move = native.project_tools.move_project_file

    def record(*args, **kwargs):
        assert snapshot() == before
        assert kwargs['states'] and 'res://old/a.gd.uid' in args[2]
        events.append('record')
        return 'entry'

    def move_file(project, src, dest):
        assert events and events[0] == 'record'
        events.append(src)
        if failure == 'move' and src == 'res://old/b.gd':
            raise OSError('second move')
        return move(project, src, dest)

    def commit(project, entry):
        assert entry == 'entry' and b'res://new/a.gd' in user.read_bytes()
        events.append('commit')
        raise OSError('commit failed')

    def abort(project, entry):
        assert entry == 'entry' and snapshot() == before
        events.append('abort')

    monkeypatch.setattr(native.project_tools, 'move_project_file', move_file)
    monkeypatch.setattr(native.history_manager, 'record_batch_change', record)
    monkeypatch.setattr(native.history_manager, 'commit_change', commit)
    monkeypatch.setattr(native.history_manager, 'abort_change', abort)
    if failure in ('sync', 'cleanup'):
        def fail_sync(fd):
            assert events == ['record']
            raise OSError('cannot sync patch')

        monkeypatch.setattr(native.os, 'fsync', fail_sync)
        if failure == 'cleanup':
            def deny_cleanup(path):
                assert '.agent_refactor_' in path
                raise PermissionError('cleanup denied')

            monkeypatch.setattr(native.os, 'remove', deny_cleanup)
            with pytest.raises(native.MoveRecoveryError, match='cleanup denied') as error:
                native.apply_prepared_file_rename(str(root), prepared)
            assert error.value.journal_entry_id == 'entry'
            assert events == ['record'] and user.read_bytes() == before[user.relative_to(root)]
            return
        with pytest.raises(OSError, match='cannot sync patch'):
            native.apply_prepared_file_rename(str(root), prepared)
        assert events == ['record', 'abort'] and snapshot() == before
        return
    if failure == 'stale':
        user.write_bytes(b'# local edit\n')
        edited = snapshot()
        with pytest.raises(native.StaleFileRefactorError):
            native.apply_prepared_file_rename(str(root), prepared)
        assert snapshot() == edited and events == []
        return
    with pytest.raises(OSError, match='second move|commit failed'):
        native.apply_prepared_file_rename(str(root), prepared)
    expected = ['record', 'res://old/a.gd', 'res://old/b.gd']
    if failure == 'commit':
        expected += ['commit', 'res://new/b.gd']
    assert events == expected + ['res://new/a.gd', 'abort']
    assert snapshot() == before
