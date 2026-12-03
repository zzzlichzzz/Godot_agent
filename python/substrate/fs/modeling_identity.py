"""Case-preserving physical recipient identity for private modeling state."""
import hashlib
from pathlib import Path


def project_digest(project_root):
    # Path.resolve owns alias resolution. Never case-fold its physical result:
    # Windows directories can be case-sensitive as well as POSIX directories.
    root = Path(project_root).resolve().as_posix().rstrip('/')
    return hashlib.sha256(root.encode('utf-8')).hexdigest()
