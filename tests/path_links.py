"""Python 3.11-compatible junction detection for byte-exact reference snapshots."""
import os
import stat


def is_junction(path):
    # lstat never follows the entry. Do not replace this with exists()/resolve(),
    # or silently treat permission errors as proof that a directory is safe.
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    return getattr(info, 'st_reparse_tag', 0) == stat.IO_REPARSE_TAG_MOUNT_POINT
