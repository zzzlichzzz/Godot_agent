"""Godot path separators must not change containment or history policy by host OS."""
import posixpath
import ntpath
import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest
from tests.py.context.observations import references


@pytest.fixture
def posix_identity(monkeypatch, tmp_path):
    # Exercise the real identity primitives with an explicit POSIX path dialect.
    # No stdlib module is mutated and neither resolver needs these files to exist.
    with references(tmp_path) as subjects, monkeypatch.context() as model:
        guard = subjects['guard']
        model.setattr(guard, 'os', SimpleNamespace(path=posixpath, sep='/', curdir='.'))
        yield guard


@pytest.mark.parametrize('name', ['_resolve_safe_path', '_resolved_project_path'])
@pytest.mark.parametrize('path', ['../outside/private.gd', '..\\outside\\private.gd',
                                 'res://src/../../outside/private.gd',
                                 'res://src\\..\\..\\outside\\private.gd'])
def test_both_separator_spellings_reject_the_same_escape(posix_identity, name, path):
    with pytest.raises(ValueError, match='Путь вне проекта'):
        getattr(posix_identity, name)('/capture/project', path)


@pytest.mark.parametrize('path', ['res://.agent_history/private.gd',
                                 'res://.agent_history\\private.gd'])
def test_history_alias_cannot_bypass_legacy_guard(posix_identity, path):
    with pytest.raises(ValueError, match='истории'):
        posix_identity._resolve_safe_path('/capture/project', path)


@pytest.mark.parametrize('path', ['res://src/public.gd', 'res://src\\public.gd'])
def test_valid_godot_paths_have_the_same_canonical_identity(posix_identity, path):
    expected = ('/capture/project', '/capture/project/src/public.gd', 'res://src/public.gd')
    assert posix_identity._resolved_project_path('/capture/project', path) == expected
    assert posix_identity._resolve_safe_path('/capture/project', path) == expected[1]


@pytest.mark.parametrize('name', ['_resolve_safe_path', '_resolved_project_path'])
@pytest.mark.parametrize('path', ['C:/outside/private.gd', 'c:\\outside\\private.gd',
                                 'res://C:/outside/private.gd', 'C:private.gd'])
def test_foreign_drive_syntax_cannot_become_a_posix_project_relative_name(posix_identity, name, path):
    with pytest.raises(ValueError, match='Путь вне проекта'):
        getattr(posix_identity, name)('/capture/project', path)


def test_native_windows_absolute_project_identity_remains_valid(monkeypatch, tmp_path):
    with references(tmp_path) as subjects, monkeypatch.context() as model:
        guard = subjects['guard']
        model.setattr(guard, 'os', SimpleNamespace(path=ntpath, sep='\\', curdir='.'))
        root, absolute, resource = guard._resolved_project_path(
            'C:\\capture\\project', 'C:/capture/project/src/public.gd')
        assert ntpath.normcase(root) == 'c:\\capture\\project'
        assert ntpath.normcase(absolute) == 'c:\\capture\\project\\src\\public.gd'
        assert resource == 'res://src/public.gd'
        assert guard._resolve_safe_path(root, absolute) == absolute
        for resolver in (guard._resolve_safe_path, guard._resolved_project_path):
            with pytest.raises(ValueError, match='Путь вне проекта'):
                resolver(root, 'D:/outside/private.gd')


def test_real_native_project_denies_backslash_escape_without_outside_access(tmp_path):
    project = tmp_path / 'project'
    outside = tmp_path / 'outside'
    project.mkdir()
    outside.mkdir()
    private = outside / 'private.gd'
    private.write_bytes(b'outside sentinel\n')
    with references(tmp_path) as subjects:
        guard = subjects['guard']
        for path in ('../outside/private.gd', '..\\outside\\private.gd'):
            assert not guard.can_read_project_path(path, str(project))
            with pytest.raises(ValueError, match='Путь вне проекта'):
                guard._resolve_safe_path(str(project), path)
    assert private.read_bytes() == b'outside sentinel\n'
    assert list(project.iterdir()) == []


def test_push_keeps_native_separator_and_original_failed_guard_cases():
    quick = (Path(__file__).resolve().parents[3] / '.github/workflows/verification.yml').read_text('utf-8').split('  full-linux:', 1)[0]
    assert '--test tests/py/security/test_project_separator_identity.py' in quick
    complete_corpus = '--test tests/py/context/test_librarian_corpus.py\n' in quick
    for index in (14, 15, 17):
        assert complete_corpus or f'--test tests/py/context/test_librarian_corpus.py::test_guard72[guard-{index:02d}]' in quick


def test_separator_transition_preserves_the_original_pinned_source():
    from tests.py.project.revision import before_separator_identity
    relative = 'python/substrate/project/project_tools.py'
    raw = (Path(__file__).resolve().parents[3] / relative).read_bytes()
    original = before_separator_identity(relative, raw)
    assert (len(original), hashlib.sha256(original).hexdigest()) == (
        102471, '79e9b035bd211f4a44623573d64f88f5bf47a049725c18dc90d985f47c6a7877')
    assert original.count(b'\n') == original.count(b'\r\n') == 1960


@pytest.mark.parametrize('needle', [b'import errno', b".replace('\\\\', '/')"])
def test_separator_transition_rejects_changed_source(needle):
    from tests.py.project.revision import before_separator_identity
    relative = 'python/substrate/project/project_tools.py'
    raw = (Path(__file__).resolve().parents[3] / relative).read_bytes()
    assert needle in raw
    with pytest.raises(ValueError, match='source endpoint'):
        before_separator_identity(relative, raw.replace(needle, needle + b' ', 1))


def test_separator_transition_leaves_unrelated_source_bytes_untouched():
    from tests.py.project.revision import before_separator_identity
    raw = b'unchanged\r\n\x00mixed\n'
    assert before_separator_identity('unrelated.py', raw) is raw


def test_foreign_drive_transition_restores_the_reviewed_separator_endpoint():
    from tests.py.project.revision import before_foreign_drive_identity
    relative = 'python/substrate/project/project_tools.py'
    raw = (Path(__file__).resolve().parents[3] / relative).read_bytes()
    previous = before_foreign_drive_identity(relative, raw)
    assert (len(previous), hashlib.sha256(previous).hexdigest()) == (
        102513, 'bf56de3b5f0e94a94b5b129bfed991c4d5445b4da118c241ff1ff12022163295')
    assert previous.count(b'\r\n') == previous.count(b'\n') == 1960


def test_foreign_drive_transition_rejects_a_changed_guard():
    from tests.py.project.revision import before_foreign_drive_identity
    relative = 'python/substrate/project/project_tools.py'
    raw = (Path(__file__).resolve().parents[3] / relative).read_bytes()
    needle = b"rel[1:2] == ':'"
    assert raw.count(needle) == 2
    with pytest.raises(ValueError, match='source endpoint'):
        before_foreign_drive_identity(relative, raw.replace(needle, b"rel[1:2] == '?'", 1))
