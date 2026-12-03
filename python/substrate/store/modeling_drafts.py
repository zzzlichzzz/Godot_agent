"""Bounded external storage for isolated modeling proposals."""
import os
import re
import stat
from time import time
from python.kernel.errors import AppError


NAME = re.compile(r'^[A-Za-z0-9_-]{1,64}$')


class ModelingDraftStore:
    """Stores proposal checkpoints beside, but outside, working sessions."""
    def __init__(self, modeling_store):
        self.store = modeling_store
        self.root = os.path.join(modeling_store.root, 'drafts')

    def _path(self, draft_id):
        if not isinstance(draft_id, str) or not NAME.fullmatch(draft_id):
            raise AppError('invalid_input', 'Некорректный ID черновика.')
        return os.path.join(self.root, draft_id+'.json')

    def load(self, draft_id):
        path = self._path(draft_id)
        return self.store._load(path)

    def save(self, draft_id, before_digest, payload):
        path = self._path(draft_id)
        self.store._save(path, before_digest, payload)

    def ids(self):
        if not os.path.isdir(self.root):
            return []
        return sorted({name.split('.')[0] for name in os.listdir(self.root)
                      if name.endswith(('.json','.intent')) and NAME.fullmatch(name.split('.')[0])})

    def prune_completed(self,now=None):
        """Caller holds store lock. Never remove active drafts, WAL or unknown files."""
        cutoff=(time() if now is None else now)-7*86400
        for id in self.ids():
            path=self._path(id)
            if os.path.lexists(path[:-5]+'.intent') or not os.path.isfile(path):continue
            info=os.lstat(path)
            if not stat.S_ISREG(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:continue
            payload=self.load(id)
            if payload.get('status') not in ('accepted','rejected'):continue
            ended=payload.get('updated_at')
            if type(ended) not in (int,float) or ended>=cutoff:continue
            # Recheck exact envelope and file identity before owned completed-state cleanup.
            if self.load(id)==payload and os.lstat(path)==info:os.remove(path)
