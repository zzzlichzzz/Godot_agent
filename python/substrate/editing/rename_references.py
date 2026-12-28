"""Reference deltas for the native file and directory previews. Snapshot IO only."""
import hashlib
import os
from pathlib import Path

from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.substrate.project.project_tools import build_diff_preview, can_reference_project_path, can_write_project_path


def reference_patch(source, after, count):
    raw, path = source['raw'], source['path']
    diff = build_diff_preview(source['text'], after)
    diff.update(path=path, action='patch_file')
    return dict(action='patch_file', path=path, absolute=source['absolute'], diff=diff,
                before_hash=hashlib.sha256(raw).hexdigest(), before_bytes=raw,
                after_bytes=after.encode('utf-8-sig' if source['bom'] else 'utf-8'), occurrences=count)


def _incomplete(_error):
    raise AppError('unavailable', 'Не удалось завершить обход исходников C#.') from None


def _sources(root, policy, fingerprint):
    for folder, dirs, files in os.walk(root, onerror=_incomplete):
        dirs[:] = sorted(name for name in dirs if name.casefold() not in {
            '.git', '.godot', '.import', '__pycache__', '.agent_history', 'node_modules',
        })
        for name in sorted(files):
            if not name.casefold().endswith('.cs'):
                continue
            source = Path(folder) / name
            path = 'res://' + source.relative_to(root).as_posix()
            if not can_reference_project_path(path, root, **policy):
                continue
            try:
                with source.open('rb') as stream:
                    raw = stream.read(READ_TEXT_MAX_BYTES + 1)
            except OSError:
                raise AppError('unavailable', 'Не удалось прочитать исходник C#: ' + path) from None
            if len(raw) > READ_TEXT_MAX_BYTES:
                raise AppError('invalid_input', 'Файл C# превышает лимит проверки ссылок: ' + path)
            try:
                text = raw.decode('utf-8-sig')
            except UnicodeDecodeError:
                raise AppError('invalid_input', 'Для проверки ссылок C# нужен UTF-8: ' + path) from None
            fingerprint.update(path.encode('utf-8') + b'\0' + hashlib.sha256(raw).digest())
            yield dict(path=path, absolute=str(source), raw=raw, text=text, bom=raw.startswith(b'\xef\xbb\xbf'))


def csharp_fingerprint(root, policy):
    """Repeat the same bounded scan at apply time, without retaining or reparsing sources."""
    fingerprint = hashlib.sha256()
    for _ in _sources(root, policy, fingerprint):
        pass
    return fingerprint.hexdigest()


def add_csharp_references(files, root, moves, allow_addons, allow_self_edit, addon_dir, rewrite_csharp, *, directory=None):
    """Scan each permitted C# source once, even when many resources move together."""
    policy = dict(allow_addons=allow_addons, allow_self_edit=allow_self_edit, addon_dir=addon_dir)
    total = 0
    rewrite = rewrite_csharp(moves, directory=directory) if rewrite_csharp else None
    fingerprint = hashlib.sha256()
    for source in _sources(root, policy, fingerprint):
        path = source['path']
        if rewrite is None:
            raise AppError('unavailable', 'Проверка ссылок C# не подключена: ' + path)
        after, count = rewrite(path, source['text'])
        if count:
            if not can_write_project_path(path, root, **policy):
                raise AppError('denied', 'Нельзя обновить ссылку C# в защищённом файле: ' + path)
            files.append(reference_patch(source, after, count))
            total += count
    return total, fingerprint.hexdigest()
