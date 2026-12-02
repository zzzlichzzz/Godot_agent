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
    # POSIX stat has neither field nor constant. Keep the actual Windows tag
    # comparison (including synthetic cross-platform checks), never 0 == 0.
    return getattr(info, 'st_reparse_tag', None) == getattr(
        stat, 'IO_REPARSE_TAG_MOUNT_POINT', 0xA0000003)
