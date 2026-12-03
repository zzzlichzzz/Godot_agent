"""Genuine root aliases must not turn a permitted scan into an empty result."""
from contextlib import contextmanager
import ctypes
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from tests.path_links import create_directory_link, remove_directory_link
from tests.py.chat_k1.isolation import isolated_chat_native_generation
from tests.py.project.observations import references, snapshot


@pytest.fixture
def project(tmp_path):
    root = tmp_path / 'actual parent' / 'real project directory'
    payloads = {
        'project.godot': b'[application]\nconfig/name="scan alias"\n',
        'scripts/player.gd': b'extends Node\nfunc take_damage():\n    pass\n',
        '.agent_history/hidden.gd': b'func take_damage(): pass\n',
        'addons/vendor/tool.gd': b'func take_damage(): pass\n',
        '.godot/cache.gd': b'func take_damage(): pass\n',
    }
    for name, raw in payloads.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'secret.gd').write_bytes(b'func take_damage(): pass\n')
    neighbor = root.with_name(root.name + '-neighbor')
    neighbor.mkdir()
    (neighbor / 'secret.gd').write_bytes(b'func take_damage(): pass\n')
    create_directory_link(outside, root / 'escape')
    try:
        with references(tmp_path / 'state') as modules:
            yield root, outside, neighbor, modules['project_tools']
    finally:
        remove_directory_link(root / 'escape')


@contextmanager
def root_alias(root, folder, kind):
    link = folder / ('linked ' + kind)
    create_directory_link(root if kind == 'root' else root.parent, link)
    alias = link if kind == 'root' else link / root.name
    try:
        assert str(alias) != str(root) and os.path.samefile(alias, root)
        assert os.path.realpath(alias) == os.path.realpath(root)
        yield str(alias)
    finally:
        remove_directory_link(link)


@pytest.mark.parametrize('kind', ['root', 'ancestor'])
def test_scan_context_recognizes_only_proven_root_aliases(project, tmp_path, kind):
    root, outside, neighbor, tools = project
    with root_alias(root, tmp_path, kind) as alias:
        before = snapshot(tmp_path)
        context = tools._ScanPolicyContext(alias)
        assert context.rel_dir(alias) == ''
        assert context.rel_dir(os.path.abspath(alias)) == ''
        assert context.rel_dir(str(root)) == ''
        assert context.rel_dir(str(outside)) is None
        assert context.rel_dir(str(neighbor)) is None
        assert context.lookup(str(outside), 'secret.gd') is None
        assert context.lookup(str(neighbor), 'secret.gd') is None
        assert context.lookup(alias, 'scripts', True) == (
            'res://scripts', str(root / 'scripts'), 'scripts')
        assert snapshot(tmp_path) == before


def assert_search(tools, root, alias):
    expected = tools.search_project_text(str(root), 'take_damage')
    assert expected[1] is False
    assert [row['path'] for row in expected[0]] == ['res://scripts/player.gd']
    assert tools.can_read_project_path('res://scripts/player.gd', alias)
    assert not tools.can_read_project_path('res://escape/secret.gd', alias)
    assert not tools.can_read_project_path('res://.agent_history/hidden.gd', alias)
    assert not tools.can_read_project_path('res://addons/vendor/tool.gd', alias)
    assert tools.search_project_text(alias, 'take_damage') == expected


@pytest.mark.parametrize('kind', ['root', 'ancestor'])
def test_genuine_root_alias_search_preserves_policy_and_bytes(
        project, tmp_path, kind, record_property):
    root, _outside, _neighbor, tools = project
    with root_alias(root, tmp_path, kind) as alias:
        before = snapshot(tmp_path)
        assert_search(tools, root, alias)
        record_property('root_alias', 'Windows junction' if os.name == 'nt'
                        else 'POSIX directory symlink')
        if os.name == 'nt':
            from ctypes import wintypes
            function = ctypes.WinDLL('kernel32', use_last_error=True).GetShortPathNameW
            function.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
            function.restype = wintypes.DWORD
            buffer = ctypes.create_unicode_buffer(32768)
            size = function(str(root), buffer, len(buffer))
            if not size or size >= len(buffer):
                raise ctypes.WinError(ctypes.get_last_error())
            short = buffer.value
            assert os.path.samefile(short, root)
            if os.path.normcase(short) != os.path.normcase(str(root)):
                assert_search(tools, root, short)
                record_property('native_8dot3', 'distinct alias verified')
            else:
                record_property('native_8dot3', 'not supplied; no 8.3 proof claimed')
        assert snapshot(tmp_path) == before


class PathCalls:
    """Count genuine resolution calls without changing process-global os.path."""
    def __init__(self, original, calls):
        self.original, self.calls = original, calls

    def __getattr__(self, name):
        return getattr(self.original, name)

    def realpath(self, path, *args, **kwargs):
        self.calls.append(os.fspath(path))
        return self.original.realpath(path, *args, **kwargs)


@pytest.mark.parametrize('kind', ['root', 'ancestor'])
def test_root_alias_cache_needs_no_per_entry_realpath(project, tmp_path, kind):
    root, _outside, _neighbor, tools = project
    with root_alias(root, tmp_path, kind) as alias:
        calls = []
        view = SimpleNamespace(**{name: getattr(os, name) for name in dir(os)
                                  if not name.startswith('__')})
        view.path = PathCalls(os.path, calls)
        with patch.object(tools, 'os', view):
            context = tools._ScanPolicyContext(alias)
            assert len(calls) == 2
            assert context.rel_dir(alias) == ''
            assert context.lookup(alias, 'scripts', True)[0] == 'res://scripts'
            assert context.lookup(os.path.join(alias, 'scripts'), 'player.gd')[0] == (
                'res://scripts/player.gd')
            assert len(calls) == 2


def test_scan_root_transition_restores_the_reviewed_drive_endpoint():
    from tests.py.project.revision import before_scan_root_alias_identity
    relative = 'python/substrate/project/project_tools.py'
    raw = (Path(__file__).resolve().parents[3] / relative).read_bytes()
    previous = before_scan_root_alias_identity(relative, raw)
    assert (len(previous), hashlib.sha256(previous).hexdigest()) == (
        102824, 'e8c8664a381b13d8ae2fd270ac55580a5a6cfdcb56edae3ceed34d0fda37af54')
    assert previous.count(b'\r\n') == previous.count(b'\n') == 1964


@pytest.mark.parametrize('needle', [b'import errno', b'self._rel_dirs', b"rel[1:2]"])
def test_scan_root_transition_rejects_changed_source(needle):
    from tests.py.project.revision import before_scan_root_alias_identity
    relative = 'python/substrate/project/project_tools.py'
    raw = (Path(__file__).resolve().parents[3] / relative).read_bytes()
    assert needle in raw
    with pytest.raises(ValueError, match='source endpoint'):
        before_scan_root_alias_identity(relative, raw.replace(needle, needle + b' ', 1))


def test_scan_root_transition_preserves_unrelated_bytes():
    from tests.py.project.revision import before_scan_root_alias_identity
    raw = b'unchanged\r\n\x00mixed\n'
    assert before_scan_root_alias_identity('unrelated.py', raw) is raw
