"""Reference snapshots must work on Python 3.11 without traversing junctions."""
import os
import builtins
from pathlib import Path
import stat
import sys
from types import SimpleNamespace
from types import ModuleType

import pytest

from tests.py.context.observations import state
from tests.py.context.observations import references
from tests.py.project.observations import snapshot
from tests import path_links


def test_guard_replay_imports_without_windows_api(monkeypatch):
    original = builtins.__import__
    def import_without_windows(name, *args, **kwargs):
        if name == '_winapi':
            raise ModuleNotFoundError("No module named '_winapi'")
        return original(name, *args, **kwargs)
    source = Path(__file__).resolve().parents[1] / 'context/guard_operations.py'
    with monkeypatch.context() as scoped:
        scoped.setattr(builtins, '__import__', import_without_windows)
        exec(compile(source.read_bytes(), str(source), 'exec'), {})


def test_directory_link_can_be_retargeted_without_changing_either_tree(tmp_path):
    first = tmp_path / 'first'; first.mkdir()
    second = tmp_path / 'second'; second.mkdir()
    (first / 'one').write_bytes(b'one')
    (second / 'two').write_bytes(b'two')
    link = tmp_path / 'link'
    path_links.create_directory_link(first, link)
    assert link.resolve() == first.resolve()
    path_links.remove_directory_link(link)
    assert not link.exists() and not link.is_symlink()
    path_links.create_directory_link(second, link)
    assert link.resolve() == second.resolve()
    path_links.remove_directory_link(link)
    assert (first / 'one').read_bytes() == b'one'
    assert (second / 'two').read_bytes() == b'two'
    with pytest.raises(ValueError, match='not a directory link'):
        path_links.remove_directory_link(first)
    assert first.is_dir()


def test_reference_walkers_refuse_real_directory_links(tmp_path):
    root = tmp_path / 'project'; root.mkdir()
    outside = tmp_path / 'outside'; outside.mkdir()
    (outside / 'private.txt').write_text('must not be read', encoding='utf-8')
    (root / 'public.txt').write_text('public', encoding='utf-8')
    link = root / 'link'
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(outside), str(link))
    else:
        link.symlink_to(outside, target_is_directory=True)
    try:
        first = snapshot(root)
        second = state(root, tmp_path)
        assert first['links'] == ['link'] and set(first['files']) == {'public.txt'}
        assert set(second['files']) == {'public.txt'} and not second['dirs']
    finally:
        if os.name == 'nt':
            link.rmdir()
        else:
            link.unlink()


def test_junction_tag_not_directory_existence_proves_safety(monkeypatch):
    with monkeypatch.context() as scoped:
        scoped.setattr(path_links.os, 'lstat', lambda _: SimpleNamespace(
            st_reparse_tag=0xA0000003))
        assert path_links.is_junction('entry')
        scoped.setattr(path_links.os, 'lstat', lambda _: SimpleNamespace(st_reparse_tag=0))
        assert not path_links.is_junction('entry')
        def denied(_):
            raise PermissionError('metadata unavailable')
        scoped.setattr(path_links.os, 'lstat', denied)
        with pytest.raises(PermissionError):
            path_links.is_junction('entry')


@pytest.mark.parametrize('tag,expected', [(None, False), (0, False),
                                        (0xA0000003, True), (0xA000000C, False)])
def test_junction_detection_without_windows_stat_constants(monkeypatch, tag, expected):
    with monkeypatch.context() as scoped:
        scoped.delattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', raising=False)
        info = SimpleNamespace() if tag is None else SimpleNamespace(st_reparse_tag=tag)
        scoped.setattr(path_links.os, 'lstat', lambda _: info)
        assert path_links.is_junction('entry') is expected


def test_reference_scope_isolates_and_restores_foreign_legacy_names(tmp_path, monkeypatch):
    foreign = {name: ModuleType(name) for name in ('function_card', 'ml_data',
        'ml_project_index', 'ml_train', 'ml_model', 'ml_tokenizer', 'ml_github')}
    for name, value in foreign.items():
        monkeypatch.setitem(sys.modules, name, value)
    with references(tmp_path / 'reference'):
        assert not (foreign.keys() & sys.modules.keys())
    assert all(sys.modules[name] is value for name, value in foreign.items())
