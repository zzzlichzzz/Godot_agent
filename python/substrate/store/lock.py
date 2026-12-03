"""Crash-safe project lease with fail-closed legacy marker compatibility (ADR-0114)."""
import errno
import json
import math
import os
import re
import stat
import time
import uuid
from .os_lease import OSLease


def _marker(path):
    try:
        info=os.lstat(path)
    except FileNotFoundError:
        return None,None
    if not stat.S_ISREG(info.st_mode) or getattr(info,'st_file_attributes',0) & 0x400:
        return b'',None
    with open(path,'rb') as handle:
        raw=handle.read(16385)
    try:
        pairs=json.loads(raw.decode('utf-8'),object_pairs_hook=tuple)
        if type(pairs) is not tuple:
            return raw,None
        row=dict(pairs)
        valid=(len(raw)<=16384 and len(row)==len(pairs) and
               set(row)=={'version','protocol','lease_id','pid','at'} and
               type(row['version']) is int and row['version']==2 and row['protocol']=='os-lease-v1' and
               isinstance(row['lease_id'],str) and re.fullmatch('[a-f0-9]{32}',row['lease_id']) and
               type(row['pid']) is int and row['pid']>0 and
               type(row['at']) in (int,float) and math.isfinite(row['at']) and row['at']>=0)
    except (ValueError,TypeError,UnicodeError,OverflowError):
        valid=False
    return raw,row if valid else None


class FileLock(object):
    """Эксклюзивный лок на интервал применения плана."""

    def __init__(self, state_dir, name="project.lock"):
        self.state_dir = os.path.abspath(str(state_dir))
        self.name = str(name)
        self._lease=OSLease(self.path+'.lease')
        self._owned=None

    @property
    def path(self):
        return os.path.join(self.state_dir, self.name)

    def acquire(self):
        """Kernel ownership, then an atomic diagnostic marker; PID/age never steal."""
        if self._owned is not None or not self._lease.acquire():
            return False
        temporary=None
        acquired=False
        try:
            previous,marker=_marker(self.path)
            if previous is not None and marker is None:
                return False
            lease_id=uuid.uuid4().hex
            raw=json.dumps(dict(version=2,protocol='os-lease-v1',lease_id=lease_id,
                pid=os.getpid(),at=time.time()),sort_keys=True,separators=(',',':')).encode('ascii')
            temporary=self.path+'.'+lease_id+'.tmp'
            with open(temporary,'xb') as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            if previous is None:
                os.link(temporary,self.path)  # atomic absent-only publication; legacy O_EXCL interoperates
            else:
                if _marker(self.path)[0]!=previous:
                    return False
                os.replace(temporary,self.path)  # never an absent-name gap for legacy instances
            self._owned=raw
            acquired=True
            return True
        except OSError as exc:
            if exc.errno in (errno.EEXIST,errno.EACCES):
                return False
            raise
        finally:
            try:
                if temporary is not None:
                    try:
                        os.remove(temporary)
                    except FileNotFoundError:
                        pass
            finally:
                if not acquired:
                    self._lease.release()

    def release(self):
        if self._owned is None:
            return
        try:
            if _marker(self.path)[0]==self._owned:
                os.remove(self.path)
        finally:
            self._owned=None
            self._lease.release()

    def held(self):
        return os.path.isfile(self.path)

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError("лок занят: %s" % self.path)
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False
