"""Pruned filesystem walks must not enumerate or read denied descendants."""
import os
from pathlib import Path

import pytest

from python.kernel.paths import PathPolicy
from python.modules.code_intel.shared import symbol_index
from python.substrate.fs.disk_fs import DiskFileSystem
from python.substrate.fs.memory_fs import MemoryFileSystem


@pytest.mark.parametrize('adapter', ['memory', 'disk'])
@pytest.mark.parametrize('allow_addons,allow_self_edit',
                         [(False, False), (True, False), (False, True), (True, True)])
def test_index_prunes_denied_descendants_and_reports_only_encountered_failures(
        adapter, allow_addons, allow_self_edit, tmp_path, monkeypatch):
    project = tmp_path / 'project'
    own = 'addons/renamed_agent'
    foreign = 'addons/other_plugin'
    sources = {'a.gd': 'extends Node\n', 'broken.gd': 'extends Node\n',
               own + '/self.gd': 'extends Node\n',
               foreign + '/plugin.gd': 'extends Node\n',
               '.agent_history/secret.gd': 'extends Node\n'}
    for rel, text in sources.items():
        path = project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    fs = MemoryFileSystem(sources) if adapter == 'memory' else DiskFileSystem(str(project))
    policy = PathPolicy(project, allow_addons=allow_addons, allow_self_edit=allow_self_edit,
                        agent_dir=project / own)
    denied = {'.agent_history'}
    if not allow_self_edit:
        denied.add(own)
    if not allow_addons:
        denied.add(foreign)
    if not (allow_addons or allow_self_edit):
        denied.add('addons')
    seen, reads, walked = [], [], []
    list_entries, read_text, scandir = fs.list_entries, fs.read_text, os.scandir

    def entries(subdir='', accept=None):
        assert accept is not None
        def checked(row):
            assert not any(row['path'].startswith(parent + '/') for parent in denied)
            seen.append(dict(row))
            return accept(row)
        return list_entries(subdir, checked)

    def read(rel):
        assert not any(rel.startswith(parent + '/') for parent in denied)
        reads.append(rel)
        if rel == 'broken.gd':
            raise PermissionError('fixture unreadable file')
        return read_text(rel)

    def scan(folder):
        rel = Path(folder).relative_to(project).as_posix()
        assert not any(rel == parent or rel.startswith(parent + '/') for parent in denied)
        walked.append(rel)
        return scandir(folder)

    def no_flat_walk():
        raise AssertionError('entries-capable filesystem must retain policy pruning')

    monkeypatch.setattr(fs, 'list_entries', entries)
    monkeypatch.setattr(fs, 'read_text', read)
    monkeypatch.setattr(fs, 'list_files', no_flat_walk)
    if adapter == 'disk':
        monkeypatch.setattr(os, 'scandir', scan)
    index = symbol_index.build(fs, policy)
    expected = {'a.gd'}
    if allow_addons:
        expected.add(foreign + '/plugin.gd')
    if allow_self_edit:
        expected.add(own + '/self.gd')
    assert {entry['rel'] for entry in index['files']} == expected
    assert set(reads) == expected | {'broken.gd'}
    assert index['skipped'] == ['broken.gd']
    assert any(row == {'path': '.agent_history', 'type': 'dir'} for row in seen)
    if adapter == 'disk':
        assert '.' in walked
    assert all((project / rel).read_text(encoding='utf-8') == text
               for rel, text in sources.items())
