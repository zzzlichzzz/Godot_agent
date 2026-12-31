"""Consumer-owned read seam and snapshot orchestration (D6); no effect ports."""
import errno
from typing import Protocol

from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES

from .domain import refs


class FileSystem(Protocol):
    def list_files(self) -> list[str]: ...
    def read_raw(self, rel: str) -> bytes: ...
    def is_file(self, rel: str) -> bool: ...
    def exists(self, rel: str) -> bool: ...


def metadata(fs, path):
    try:
        return fs.is_file(path[6:]), fs.exists(path[6:])
    except PermissionError:
        raise AppError("invalid_input", "Путь вне проекта отклонен: %s" % path) from None


def read_project(fs, policy, old, is_directory, existing_paths=None, *, issues=None):
    documents, existing, unsafe = {}, set(), set()
    if not is_directory:
        try:
            raw = fs.read_raw(old[6:])
            text, bom = refs.decode(raw)
        except FileNotFoundError:
            raise AppError("not_found", "Исходный файл не найден: %s" % old) from None
        except PermissionError:
            raise AppError("invalid_input", "Путь вне проекта отклонен: %s" % old) from None
        except OSError as exc:
            raise AppError("invalid_input", str(exc.strerror or exc)) from None
        documents[old] = {"text": text, "bom": bom}
        if issues is not None:
            _check_source(old, raw, issues)
    for rel in fs.list_files() if existing_paths is None else existing_paths:
        path = 'res://' + rel
        moving = is_directory and rel.startswith(old[6:] + '/')
        extra = issues is not None and (path in (old + '.uid', old + '.import') or
                (rel.lower().endswith('.cs') and 'node_modules' not in rel.lower().split('/')[:-1]))
        candidate = moving or extra or refs.eligible(rel)
        try:
            if fs.is_file(rel):
                existing.add(rel)
        except OSError as exc:
            if issues is None and not isinstance(exc, PermissionError):
                raise
            unsafe.add(rel)
            if issues is not None and candidate and refs.visible(rel, policy):
                issues[path] = 'unreadable'
            continue
        if not candidate or path == old or not refs.visible(rel, policy):
            continue
        try:
            raw = fs.read_raw(rel)
        except OSError as exc:
            if issues is not None:
                issues[path] = 'too_large' if exc.errno == errno.EFBIG else 'unreadable'
            continue
        if issues is not None:
            _check_source(path, raw, issues)
        text, bom = refs.decode(raw)
        documents[path] = {"text": text, "bom": bom}
    return documents, existing, unsafe


def _check_source(path, raw, issues):
    if path.lower().endswith('.cs') and len(raw) > READ_TEXT_MAX_BYTES:
        issues[path] = 'too_large'
    elif refs.eligible(path[6:]) or path.lower().endswith(('.cs', '.uid', '.import')):
        try:
            raw.decode('utf-8')
        except UnicodeDecodeError:
            issues[path] = 'invalid_utf8'
