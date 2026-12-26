"""C.22 substrate primitives: raw transfers and actual NTFS casing."""
import os
from pathlib import Path

import pytest

from python.substrate.fs.atomic_write import AtomicFileWriter


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


def test_replacement_preserves_access_bits_and_fails_before_publication(tmp_path, monkeypatch):
    target = tmp_path / 'existing.gd'
    target.write_bytes(b'initial')
    if os.name == 'posix':
        target.chmod(0o750)
    mode = target.stat().st_mode
    writer = AtomicFileWriter(tmp_path)
    writer.write_raw(target.name, b'updated')
    assert target.read_bytes() == b'updated' and target.stat().st_mode == mode

    def fail(*_):
        raise PermissionError('refused before replace')

    monkeypatch.setattr(os, 'fchmod' if os.name == 'posix' else 'fsync', fail)
    with pytest.raises(PermissionError, match='refused before replace'):
        writer.write_raw(target.name, b'not published')
    assert files(tmp_path) == {target.name: b'updated'}
    assert target.stat().st_mode == mode


def test_stage_is_private_and_exclusive_publish_keeps_existing_file(tmp_path):
    target = tmp_path / 'owned.gd'
    target.write_bytes(b'original')
    writer = AtomicFileWriter(tmp_path)
    with pytest.raises(FileExistsError):
        with writer._staged_file(str(target), exclusive=True) as (temp, handle):
            if os.name == 'posix':
                assert os.stat(temp).st_mode & 0o077 == 0
            handle.write(b'new')
    assert files(tmp_path) == {target.name: b'original'}


if os.name == 'posix':
    def test_unconfirmed_mode_and_foreign_stage_are_not_published(tmp_path, monkeypatch):
        target = tmp_path / 'owned.gd'
        target.write_bytes(b'original')
        target.chmod(0o640)
        writer = AtomicFileWriter(tmp_path)
        with monkeypatch.context() as patch:
            patch.setattr(os, 'fchmod', lambda fd, mode: None)
            with pytest.raises(PermissionError):
                writer.write_raw(target.name, b'refused')
        assert files(tmp_path) == {target.name: b'original'}
        with pytest.raises(PermissionError):
            with writer._staged_file(str(target)) as (temp, handle):
                handle.write(b'new')
                os.unlink(temp)
                Path(temp).write_bytes(b'foreign')
        assert files(tmp_path) == {target.name: b'original', Path(temp).name: b'foreign'}


@pytest.mark.parametrize("raw", [b"", b"\x00\xff", b"\xef\xbb\xbfBOM\r\n",
                                b"a\r\nb\nc\r", b"a\nb\n", b"a\rb\r"])
def test_move_uses_raw_bytes_and_creates_only_missing_parents(tmp_path, raw):
    (tmp_path / "old.bin").write_bytes(raw)
    (tmp_path / "foreign.uid").write_bytes(b"foreign")
    writer = AtomicFileWriter(tmp_path)
    writer.move("old.bin", "nested/new.bin")
    assert files(tmp_path) == {"nested/new.bin": raw, "foreign.uid": b"foreign"}
    writer.move("nested/new.bin", "old.bin")
    assert files(tmp_path) == {"old.bin": raw, "foreign.uid": b"foreign"}
    assert not list(tmp_path.rglob("*.agent-tmp"))


def test_move_refuses_occupied_destination_without_effect(tmp_path):
    (tmp_path / "old.bin").write_bytes(b"source")
    (tmp_path / "new.bin").write_bytes(b"foreign")
    writer = AtomicFileWriter(tmp_path)
    before = files(tmp_path)
    with pytest.raises(FileExistsError):
        writer.move("old.bin", "new.bin")
    assert files(tmp_path) == before


def test_leaf_case_move_is_direct_and_inverse_restores_actual_name(tmp_path, monkeypatch):
    (tmp_path / "hero.gd").write_bytes(b"\xef\xbb\xbfraw\r\n")
    writer = AtomicFileWriter(tmp_path)
    replace, calls = os.replace, []

    def observe(src, dst):
        calls.append((Path(src).name, Path(dst).name))
        return replace(src, dst)

    monkeypatch.setattr(os, "replace", observe)
    writer.move("hero.gd", "Hero.gd")
    assert (tmp_path / "Hero.gd").resolve().name == "Hero.gd"
    writer.move("Hero.gd", "hero.gd")
    assert (tmp_path / "hero.gd").resolve().name == "hero.gd"
    assert calls == [("hero.gd", "Hero.gd"), ("Hero.gd", "hero.gd")]


@pytest.mark.parametrize("old,new", [("chars", "Chars"), ("chars/items", "Chars/Items")])
def test_directory_case_changes_actual_segments_and_inverse_bytes(tmp_path, old, new):
    directory = tmp_path / old
    directory.mkdir(parents=True)
    (directory / "hero.gd").write_bytes(b"\xef\xbb\xbfraw\r\n")
    (directory / "orphan.uid").write_bytes(b"historical uid")
    writer = AtomicFileWriter(tmp_path)
    before = files(tmp_path)
    writer.rename_dir_case(old, new)
    assert (tmp_path / new).resolve().relative_to(tmp_path.resolve()).as_posix() == new
    assert files(tmp_path) == {new + "/hero.gd": b"\xef\xbb\xbfraw\r\n",
                               new + "/orphan.uid": b"historical uid"}
    writer.rename_dir_case(new, old)
    assert files(tmp_path) == before
    assert (tmp_path / old).resolve().relative_to(tmp_path.resolve()).as_posix() == old


@pytest.mark.parametrize('old,new', [('chars', 'Chars'), ('chars/items', 'Chars/Items')])
def test_directory_case_requires_real_shared_identity(tmp_path, old, new):
    directory = tmp_path / old
    directory.mkdir(parents=True)
    raw = b'\xef\xbb\xbfraw\r\n\x00\xff\rlf\n'
    (directory / 'payload.bin').write_bytes(raw)
    (tmp_path / 'foreign.uid').write_bytes(b'foreign\r\n')
    before = files(tmp_path)
    writer = AtomicFileWriter(tmp_path)
    target = tmp_path / new
    shared = target.is_dir() and directory.samefile(target)
    assert writer.same_directory(old, new) is shared
    if not shared:
        with pytest.raises(ValueError, match='один существующий каталог'):
            writer.rename_dir_case(old, new)
        assert files(tmp_path) == before and not target.exists()
    else:
        writer.rename_dir_case(old, new)
        assert writer.actual_rel(new) == new
        assert (target / 'payload.bin').read_bytes() == raw
        assert (tmp_path / 'foreign.uid').read_bytes() == b'foreign\r\n'
        writer.rename_dir_case(new, old)
        assert files(tmp_path) == before and writer.actual_rel(old) == old


def test_dir_case_never_becomes_a_content_directory_move(tmp_path):
    (tmp_path / "chars").mkdir()
    (tmp_path / "chars/hero.bin").write_bytes(b"raw")
    writer = AtomicFileWriter(tmp_path)
    before = files(tmp_path)
    with pytest.raises(ValueError):
        writer.rename_dir_case("chars", "elsewhere")
    assert files(tmp_path) == before and not (tmp_path / "elsewhere").exists()


@pytest.mark.parametrize("method", ["move", "rename_dir_case"])
def test_transfer_primitives_reject_parent_escape(tmp_path, method):
    project = tmp_path / "project"
    project.mkdir()
    (project / "item.bin").write_bytes(b"raw")
    before = files(tmp_path)
    with pytest.raises(PermissionError):
        getattr(AtomicFileWriter(project), method)("item.bin", "../outside.bin")
    assert files(tmp_path) == before
