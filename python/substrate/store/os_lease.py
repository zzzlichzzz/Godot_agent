"""Cross-process advisory lease released by the kernel on abrupt process exit."""
import os
import threading


class OSLease:
    def __init__(self,path):
        self.path,self.handle=os.path.abspath(str(path)),None
        self._mutex=threading.Lock()

    def acquire(self):
        with self._mutex:
            if self.handle is not None:
                return False
            os.makedirs(os.path.dirname(self.path),exist_ok=True)
            handle=open(self.path,'a+b')
            try:
                if os.path.getsize(self.path)==0:
                    handle.write(b'0')
                    handle.flush()
                handle.seek(0)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                handle.close()
                return False
            self.handle=handle
            return True

    def release(self):
        with self._mutex:
            handle,self.handle=self.handle,None
            if handle is not None:
                handle.close()
