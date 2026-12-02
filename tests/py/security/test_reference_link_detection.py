"""Reference snapshots must work on Python 3.11 without traversing junctions."""
import os
import stat
import sys
from types import SimpleNamespace
from types import ModuleType

import pytest

from tests.py.context.observations import state
from tests.py.context.observations import references
from tests.py.project.observations import snapshot
from tests import path_links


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
