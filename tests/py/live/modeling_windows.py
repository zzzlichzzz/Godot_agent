"""Fault injection handles restricted to one explicitly owned Windows process job."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes as w


def kernel():
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.CreateJobObjectW.argtypes=[w.LPVOID,w.LPCWSTR]
    api.CreateJobObjectW.restype=w.HANDLE
    api.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
    api.OpenProcess.restype=w.HANDLE
    api.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE]
    api.IsProcessInJob.argtypes=[w.HANDLE,w.HANDLE,ctypes.POINTER(w.BOOL)]
    api.TerminateJobObject.argtypes=[w.HANDLE,w.UINT]
    api.CloseHandle.argtypes=[w.HANDLE]
    api.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE]
    api.CreateFileW.restype=w.HANDLE
    return api


class OwnedJob:
    def __init__(self,proc):
        self.api=kernel()
        self.handle=self.api.CreateJobObjectW(None,None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.proc=proc
        try:
            with self.process(proc.pid,0x0101) as process:
                if proc.poll() is not None or not self.api.AssignProcessToJobObject(self.handle,process):
                    raise RuntimeError('Could not assign the live test-owned process to its private job')
        except BaseException:
            self.close()
            raise

    @contextmanager
    def process(self,pid,access):
        handle=self.api.OpenProcess(access,False,pid)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            yield handle
        finally:
            self.api.CloseHandle(handle)

    def contains(self,pid):
        with self.process(pid,0x1000) as process:
            result=w.BOOL()
            if not self.api.IsProcessInJob(process,self.handle,ctypes.byref(result)):
                raise ctypes.WinError(ctypes.get_last_error())
            return bool(result.value)

    def crash(self):
        if self.proc.poll() is not None:
            raise RuntimeError('Owned process exited before crash injection')
        if not self.api.TerminateJobObject(self.handle,77):
            raise ctypes.WinError(ctypes.get_last_error())
        self.proc.wait(timeout=20)

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle=None


@contextmanager
def prevent_replace(path):
    """Keep read/write sharing, but deny deletion/replacement of this owned file."""
    api=kernel()
    handle=api.CreateFileW(str(path),0x80000000,3,None,3,0x80,None)
    if handle==w.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        api.CloseHandle(handle)
