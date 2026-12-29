"""Project-bound FileAccess/DirAccess sessions; no sockets or project initialization."""
import atexit
from base64 import b64decode
from collections import OrderedDict
import errno
import os
from queue import Empty
import shutil
import stat
from threading import RLock

from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.paths import normalize_rel

from python.substrate.engine.file_session import Session
_sessions = OrderedDict()
_lock = RLock()
MAX_BYTES = 64 * 1024 * 1024


class MissingGodot(AppError):
    def __init__(self):
        super().__init__('unavailable', 'Не найден Godot. Запустите сервер из панели Godot или укажите путь к редактору в GODOT_AGENT_GODOT_BIN.',
                         details={'stage': 'godot_start', 'reason': 'missing'})


def engine():
    binary = os.environ.get('GODOT_AGENT_GODOT_BIN') or shutil.which('godot4') or shutil.which('godot')
    if not binary or not os.path.isabs(binary) or not os.path.isfile(binary):
        raise MissingGodot()
    return binary


def _valid_reply(result, op):
    if not isinstance(result, dict):
        return False
    if result.keys() == {'errno'}:
        return type(result['errno']) is int and 0 < result['errno'] < 4096
    if result.keys() != {'value'}:
        return False
    value = result['value']
    if op == 'stat':
        return value in ('', 'file', 'dir')
    if op == 'read':
        return isinstance(value, str)
    if op == 'list':
        return (isinstance(value, list) and len(value) == 3 and isinstance(value[0], list)
                and type(value[1]) is int and value[1] >= len(value[0]) and type(value[2]) is bool
                and all(isinstance(row, list) and len(row) == 2 and isinstance(row[0], str)
                        and type(row[1]) is bool for row in value[0]))
    if op == 'classdb':
        return isinstance(value, dict)
    return type(value) is bool if op == 'stage' else value is True


def request(root, op, rel='', **fields):
    if rel and (normalize_rel(rel) != rel or ':' in rel): raise PermissionError(errno.EACCES,'неверный путь')
    key = (engine(),root)
    with _lock:
        if key not in _sessions:
            if len(_sessions) >= 3: _sessions.popitem(last=False)[1].close()
            _sessions[key] = Session(*key)
        _sessions.move_to_end(key)
        try:
            result = _sessions[key].request(dict(op=op,rel=rel,**fields))
            if not _valid_reply(result, op):
                raise ValueError('Invalid Godot reply envelope')
            if op == 'read' and 'value' in result:
                data = b64decode(result['value'], validate=True)
                if len(data) > fields['limit']:
                    raise ValueError('Oversized Godot reply')
                return data
        except (OSError, ValueError, RecursionError, Empty, EOFError) as failure:
            # A lost acknowledgement can follow an effect. Only a new caller may open a new session.
            _sessions.pop(key).close()
            reason = 'timeout' if isinstance(failure, Empty) else (
                'invalid_reply' if isinstance(failure, (ValueError, RecursionError)) else 'disconnected')
            raise AppError('unavailable', 'Godot не подтвердил файловую операцию.',
                           details={'stage': 'godot_io', 'reason': reason}) from None
    if 'errno' in result: raise OSError(result['errno'],os.strerror(result['errno']),rel)
    return result['value']


@atexit.register
def close_sessions():
    with _lock:
        while _sessions: _sessions.popitem()[1].close()


class GodotFiles:
    def __init__(self, root, max_bytes=READ_TEXT_MAX_BYTES):
        self.project_root = os.path.abspath(root); self.max_bytes = min(MAX_BYTES,max_bytes)
        self.skipped_links = set()

    def _op(self, op, rel='', **fields):
        # OS-level reparse checks supplement DirAccess.is_link (not all Windows reparse tags are links).
        path = self.project_root
        if rel and (normalize_rel(rel) != rel or ':' in rel): raise PermissionError(errno.EACCES,'неверный путь')
        reserved = getattr(os.path, 'isreserved', None)
        parts = rel.split('/') if rel else ()
        for part in ('', *parts):  # Check the root itself, then each fresh prefix.
            if part:
                if reserved and reserved(part): raise PermissionError(errno.EACCES,'reserved project path')
                path = os.path.join(path, part)
            try: info = os.lstat(path)
            except FileNotFoundError: break
            if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)) or getattr(info,'st_file_attributes',0) & 0x400:
                raise PermissionError(errno.EACCES,'linked project path')
        return request(self.project_root,op,rel,**fields)

    def classdb(self):
        try:
            return self._op('classdb')
        except (AppError, OSError):
            return {}  # Optional primitive: preserve the on-disk API fallback.

    def read_raw(self, rel): return self._op('read',rel,limit=self.max_bytes)
    def read_text(self, rel): return self.read_raw(rel).decode('utf-8-sig','replace').replace('\r\n','\n').replace('\r','\n')
    def exists(self, rel): return bool(self._op('stat',rel))
    def is_file(self, rel): return self._op('stat',rel)=='file'
    def is_dir(self, rel): return self._op('stat',rel)=='dir'

    def list_entries_bounded(self, subdir, accept, max_scanned):
        rows=[]; remaining=max_scanned; stack=[subdir]
        while stack:
            rel=stack.pop(); entries,seen,cut=self._op('list',rel,limit=remaining if remaining is not None else -1)
            if cut: return sorted(rows,key=lambda r:r['path']),True
            if len(entries) != seen: self.skipped_links.add((rel + '/' if rel else '') + '<link>')
            if remaining is not None: remaining-=seen
            sub=[]
            for name,isdir in sorted(entries):
                path=rel+'/'+name if rel else name
                row=dict(path=path,type='dir' if isdir else 'file')
                if not accept or accept(row):
                    rows.append(row)
                    if isdir: sub.append(path)
            stack.extend(reversed(sub))
        return sorted(rows,key=lambda r:r['path']),False

    def list_entries(self, subdir='', accept=None): return self.list_entries_bounded(subdir,accept,None)[0]
    def list_files(self): return [r['path'] for r in self.list_entries() if r['type']=='file']

    def list_files_filtered(self, accept):
        return [row['path'] for row in self.list_entries(accept=accept) if row['type'] == 'file']
