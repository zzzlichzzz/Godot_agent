"""OS-released advisory workspace lock; a killed server cannot strand recovery."""
import os


class WorkspaceLock:
    def __init__(self, root):
        self.root, self.handle = root, None

    def acquire(self):
        os.makedirs(self.root, exist_ok=True)
        handle = open(os.path.join(self.root,'workspace.lock'),'a+b')
        try:
            if os.path.getsize(handle.name)==0:
                handle.write(b'0')
                handle.flush()
            handle.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self.handle = handle
        return True

    def release(self):
        handle, self.handle = self.handle, None
        if handle is not None:
            handle.close()  # the OS releases the byte/flock, also on process death
