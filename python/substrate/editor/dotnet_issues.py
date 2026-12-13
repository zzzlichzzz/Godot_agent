"""Godot .NET Debug diagnostics. Never accept a report path from a mailbox."""
import csv
import hashlib
import hmac
import io
import os
import re
import stat
import sys
import time
from pathlib import Path

from python.kernel.errors import AppError
from python.kernel.paths import normalize_rel
from python.substrate.engine.structural_overlay import plain

_LIMIT = 128 * 1024


def _profile():
    if os.name == 'nt':
        return Path(os.environ.get('APPDATA', '')) / 'Godot'
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/Godot'
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share') / 'godot'


def _regular(path):
    plain(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('Not a plain file')
    return info


def _allowed(project, rel, policy):
    # Never enumerate or stat private paths, even if an editor setting or a
    # compiler row points there. Public projection also checks the active policy.
    if (normalize_rel(rel) != rel or ':' in rel or len(rel) > 1018 or not rel.isprintable()
            or rel.split('/', 1)[0].lower() == '.godot' or not policy.can_read(rel)):
        raise ValueError
    return project / rel


def _solution(project, directory, assembly, policy):
    if not isinstance(directory, str) or directory.startswith('/'):
        raise ValueError
    rel = directory.removeprefix('res://').rstrip('/')
    folder = _allowed(project, rel, policy) if rel else project
    plain(folder)
    # Do not guess between multiple solutions or search unrelated profiles.
    matches = []
    with os.scandir(folder) as paths:
        for index, entry in enumerate(paths):
            if index >= 2048:
                raise ValueError
            if entry.name.lower().endswith(('.sln', '.slnx')):
                matches.append(folder / entry.name)
                if len(matches) > 1:
                    raise ValueError
    if not matches:
        return folder / (assembly + '.sln')
    _regular(_allowed(project, matches[0].relative_to(project).as_posix(), policy))
    return matches[0]


def _report(project, metadata, policy):
    profile = _profile()
    assembly = metadata.get('assembly')
    since = metadata.get('since')
    if (not profile.is_absolute() or profile.as_posix().startswith('//') or profile.is_relative_to(project)
            or metadata.get('profile') != hashlib.sha256(profile.as_posix().encode()).hexdigest()
            or not isinstance(assembly, str) or not re.fullmatch(r'[\w. -]{1,128}', assembly)
            or assembly.strip(' .') != assembly or type(since) not in (int, float) or not 0 < since <= time.time()):
        raise ValueError
    csproj = _allowed(project, assembly + '.csproj', policy)
    project_time = _regular(csproj).st_mtime_ns
    solution = _solution(project, metadata.get('directory', ''), assembly, policy)
    # GodotSharpDirs.LogsDirPathFor uses the native absolute path, including case.
    key = hashlib.md5(str(solution).encode(), usedforsecurity=False).hexdigest()
    path = profile / 'mono' / 'build_logs' / (key + '_Debug') / 'msbuild_issues.csv'
    info = _regular(path)
    if not since <= info.st_mtime <= time.time() or info.st_mtime_ns < project_time or info.st_size > _LIMIT:
        raise ValueError
    with path.open('rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError
        raw = stream.read(_LIMIT + 1)
        current = os.fstat(stream.fileno())
    final = _regular(path)
    if (info.st_size != len(raw) or current.st_mtime_ns != info.st_mtime_ns
            or final.st_mtime_ns != info.st_mtime_ns
            or not os.path.samestat(info, final) or b'\x00' in raw):
        raise ValueError
    return csproj, raw.decode('utf-8-sig'), info


def issues(project, metadata, policy, provenance_key):
    """Return only project-bound source diagnostics; no success inference from an empty file."""
    try:
        if not isinstance(provenance_key, bytes) or len(provenance_key) != 32:
            raise ValueError
        csproj, report, info = _report(project, metadata, policy)
        items = []
        checked = set()
        for index, row in enumerate(csv.reader(io.StringIO(report, newline=''), strict=True)):
            severity, path, line, column, code, message, owner = row
            if (index >= 512 or severity not in ('warning', 'error') or Path(owner) != csproj
                    or not re.fullmatch(r'[A-Z]{1,12}[0-9]{1,8}', code) or not message.strip()
                    or not re.fullmatch('[0-9]{1,9}', line) or not re.fullmatch('[0-9]{1,9}', column)):
                raise ValueError
            source = Path(path)
            rel = source.relative_to(project).as_posix()
            if source.suffix.lower() != '.cs':
                raise ValueError
            if source not in checked:
                if _regular(_allowed(project, rel, policy)).st_mtime_ns > info.st_mtime_ns:
                    raise ValueError
                checked.add(source)
            items.append(dict(type=int(severity == 'warning'), file='res://' + rel, line=int(line),
                              message=code + ': ' + message[:2048], sequence=index + 1))
        identity = b'\0'.join(str(value).encode('ascii') for value in (
            info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
        revision = hmac.new(provenance_key, b'godot-agent-dotnet-report-v1\0' + identity,
                            hashlib.sha256).hexdigest()
        return {'items': items[-32:], 'dropped': max(0, len(items) - 32), 'status': 'report',
                'revision': revision}
    except (AppError, ValueError, OSError, csv.Error):
        return {'status': 'unavailable'}
