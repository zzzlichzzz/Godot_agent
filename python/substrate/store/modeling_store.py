"""Private bounded workspace WAL/checkpoints, never game-file IO (ADR-0113)."""
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from threading import RLock
from time import monotonic, sleep
from python.kernel.errors import AppError
from python.substrate.fs.modeling_identity import project_digest
from .workspace_lock import WorkspaceLock

MAX_BYTES = 64*1024*1024
MAX_TOTAL = 256*1024*1024
LOCK_WAIT_SECONDS = 2.0
NAME = re.compile(r'^[a-zA-Z0-9_-]{1,64}$')


def encode(value):
    try:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                         allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise AppError('conflict', 'Повреждённый checkpoint моделирования.') from None
    if len(raw)>MAX_BYTES:
        raise AppError('invalid_input', 'Лимит состояния сессии: 64 MiB.')
    return raw


class ModelingStore:
    """One external instance/project namespace. Intent survives every crash window."""
    def __init__(self, state_dir, project_root, *, namespace='modeling'):
        if namespace not in ('modeling', 'graphics', 'graphics_animation'):
            raise ValueError('Unsupported private workspace namespace')
        self.project_id = 'project_'+project_digest(project_root)[:32]
        self.root = os.path.join(os.path.abspath(state_dir), namespace, self.project_id)
        self._thread_lock, self._file_lock = RLock(), WorkspaceLock(self.root)

    @contextmanager
    def locked(self):
        with self._thread_lock:
            deadline = monotonic() + LOCK_WAIT_SECONDS
            while not self._file_lock.acquire():
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise AppError('conflict', 'Рабочее состояние занято другим процессом.',
                                   hint='Дождитесь завершения владельца; не удаляйте активный lock.')
                sleep(min(.01, remaining))
            try:
                yield
            finally:
                self._file_lock.release()

    def _path(self, session_id, suffix='.json'):
        if not isinstance(session_id, str) or not NAME.fullmatch(session_id):
            raise AppError('invalid_input', 'Некорректный ID сессии.')
        return os.path.join(self.root, session_id+suffix)

    def ids(self):
        if not os.path.isdir(self.root):
            return []
        return sorted({name.split('.')[0] for name in os.listdir(self.root)
                       if name.endswith(('.json','.intent')) and NAME.fullmatch(name.split('.')[0])})

    def _read(self, path):
        try:
            if os.path.getsize(path)>MAX_BYTES+1024:
                raise ValueError('size')
            with open(path, 'rb') as handle:
                envelope = json.load(handle)
            if set(envelope)!={'sha256','payload'}:
                raise ValueError('shape')
            raw = encode(envelope['payload'])
            if hashlib.sha256(raw).hexdigest()!=envelope['sha256']:
                raise ValueError('digest')
            return envelope['payload']
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            raise AppError('conflict', 'Повреждено восстановление моделирования.',
                           hint='Не перезаписывайте recovery; сохраните диагностическую копию.') from None

    def load(self, session_id):
        return self._load(self._path(session_id))

    def _load(self, path):
        intent = path[:-5]+'.intent'
        if os.path.exists(intent):
            # The durable record authorizes only a previously validated private
            # workspace transition. It cannot contain or apply a game-file plan.
            record = self._read(intent)
            if set(record)!={'before','after','checkpoint'}:
                raise AppError('conflict', 'Повреждён intent моделирования.')
            current = self._read(path) if os.path.exists(path) else None
            actual = self.digest(current)
            if actual not in (record['before'],record['after']):
                raise AppError('conflict', 'Checkpoint изменён после intent; восстановление остановлено.')
            if self.digest(record['checkpoint'])!=record['after']:
                raise AppError('conflict', 'Digest intent моделирования не совпадает.')
            self._atomic(path, record['checkpoint'])
            os.remove(intent)
        return self._read(path) if os.path.exists(path) else None

    @staticmethod
    def digest(value):
        return hashlib.sha256(encode(value)).hexdigest() if value is not None else None

    def save(self, session_id, before_digest, checkpoint):
        self._save(self._path(session_id), before_digest, checkpoint)

    def _save(self, path, before_digest, checkpoint):
        intent = path[:-5]+'.intent'
        current = self._load(path)
        if self.digest(current)!=before_digest:
            raise AppError('conflict', 'Состояние изменено другим клиентом.')
        raw = encode(checkpoint)
        files = [os.path.join(directory,n) for directory,_,names in os.walk(self.root) for n in names]
        total = sum(os.path.getsize(p) for p in files if p.endswith(('.json','.intent','.tmp')) and os.path.isfile(p))
        # Reserve the intent and the next checkpoint before either is allocated.
        if total+2*len(raw)+2048>MAX_TOTAL:
            raise AppError('unavailable', 'Исчерпан лимит recovery 256 MiB; закройте сохранённые сессии.')
        record = dict(before=before_digest, after=self.digest(checkpoint), checkpoint=checkpoint)
        self._atomic(intent, record)  # flush+fsync before checkpoint publication
        self._atomic(path, checkpoint)
        os.remove(intent)

    def _atomic(self, path, payload):
        raw = encode(dict(sha256=self.digest(payload), payload=payload))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # Reusing path+'.tmp' can reopen a Windows delete-pending name after a
        # previous replace, or clobber another/abandoned staging file. Keep this
        # write's exclusively created staging file on the same filesystem.
        descriptor, staged = tempfile.mkstemp(prefix=os.path.basename(path)+'.', suffix='.tmp',
                                              dir=os.path.dirname(path))
        try:
            with os.fdopen(descriptor, 'wb') as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(staged, path)
        finally:
            if os.path.isfile(staged):
                os.remove(staged)
