"""Physical no-link path validation shared by deployment IO adapters."""
from pathlib import Path
import stat


def ordinary(path):
    path = Path(path).absolute()
    for item in (path, *path.parents):
        if item.exists() or item.is_symlink():
            info = item.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError('Symlink/reparse path refused')
    return path
