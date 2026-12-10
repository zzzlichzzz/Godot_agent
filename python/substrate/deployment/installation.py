"""OS-owned installation leases; no PID authority or process termination."""
from contextlib import contextmanager
import errno
import hashlib
import os
from pathlib import Path
import tempfile

from .update_paths import ordinary


class InstallationBusy(BlockingIOError):
    """Only lease/preflight refusal before any deployment effect is retryable."""


def _windows_lock(stream, exclusive):
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class Overlapped(ctypes.Structure):
        _fields_ = [('internal', ctypes.c_size_t), ('internal_high', ctypes.c_size_t),
                    ('offset', wintypes.DWORD), ('offset_high', wintypes.DWORD), ('event', wintypes.HANDLE)]

    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.LockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                              wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(Overlapped)]
    api.UnlockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                                wintypes.DWORD, ctypes.POINTER(Overlapped)]
    handle = msvcrt.get_osfhandle(stream.fileno())
    overlapped = Overlapped()
    if not api.LockFileEx(handle, 1 | (2 if exclusive else 0), 0, 1, 0, ctypes.byref(overlapped)):
        error = ctypes.get_last_error()
        if error in (32, 33):
            raise InstallationBusy(errno.EAGAIN, 'Installation in use; close its HTTP/MCP/CLI or wait for the updater')
        raise ctypes.WinError(error)
    return lambda: api.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlapped))


@contextmanager
def lease(addon, exclusive=False):
    # Keep ADR-0104's existing helper key, including renamed addon installations.
    addon = ordinary(Path(addon).absolute())
    key = hashlib.sha256(str(addon).casefold().encode('utf-8')).hexdigest()
    path = ordinary(Path(tempfile.gettempdir()) / ('godot-agent-update-' + key + '.lock'))
    with open(path, 'a+b') as stream:
        os.chmod(path, 0o600)
        if os.name == 'nt':
            unlock = _windows_lock(stream, exclusive)
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            except BlockingIOError:
                raise InstallationBusy(errno.EAGAIN, 'Installation in use; close its HTTP/MCP/CLI or wait for the updater') from None
            unlock = lambda: fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        try:
            yield
        finally:
            unlock()  # Closing the descriptor/crashing also releases the kernel lease.


def executable_available(path):
    """Preflight old installed runtimes which predate cooperative leases."""
    path = ordinary(path)
    if not path.exists():
        return
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                   ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        api.CreateFileW.restype = wintypes.HANDLE
        api.CloseHandle.argtypes = [wintypes.HANDLE]
        # DELETE alone can succeed for a mapped executable image. Request WRITE
        # too: Windows refuses that open while the image is mapped. No bytes change.
        handle = api.CreateFileW(str(path), 0x40010000, 7, None, 3, 0x80, None)
        if handle == ctypes.c_void_p(-1).value:
            raise InstallationBusy(errno.EAGAIN, 'Installed executable is busy; close its server and MCP')
        api.CloseHandle(handle)
    elif os.name == 'posix':
        target = path.stat()
        for process in Path('/proc').iterdir():
            if not process.name.isdecimal():
                continue
            try:
                if process.stat().st_uid != os.getuid():
                    continue
                running = (process / 'exe').stat()
                if (running.st_dev, running.st_ino) == (target.st_dev, target.st_ino):
                    raise InstallationBusy(errno.EAGAIN, 'Installed executable is busy; close its server and MCP')
            except (FileNotFoundError, ProcessLookupError):
                pass
