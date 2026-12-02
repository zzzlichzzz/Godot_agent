"""Byte-verified deltas for the librarian's ephemeral, policy-filtered read tree."""
import hashlib
import os
from pathlib import Path


def refresh(root, previous):
    from . import ml_project_index as index

    root = os.path.abspath(root)
    old = previous.get('files', {}) if previous.get('root') == root else {}
    current = {}
    for folder, _, names in os.walk(root, followlinks=False):
        for name in names:
            path = Path(folder) / name
            if path.suffix.lower() not in index.EXTS:
                continue
            rel = path.relative_to(root).as_posix()
            digest = hashlib.sha256(path.read_bytes()).digest()
            stamp = path.stat()
            before = old.get(rel)
            # Preserve a real prior snapshot mtime only after byte equality.
            # This lets the native periodic insurance rebuild reuse unchanged entries.
            if before and before[0] == digest:
                os.utime(path, ns=(stamp.st_atime_ns, before[1]))
            current[rel] = (digest, path.stat().st_mtime_ns)
    data = index._load_index(root, auto_build=False)
    if data.get('root') != root:
        index.build_index(root)
    else:
        changed = sorted(rel for rel, value in current.items()
                         if rel not in old or old[rel][0] != value[0])
        known = set(old) | {item['path'] for item in data.get('files', [])
                            if isinstance(item, dict) and isinstance(item.get('path'), str)}
        deleted = sorted(known - set(current))
        if changed or deleted:
            if not index.update_entries(root, changed, deleted):
                index.build_index(root)
    return {'root': root, 'files': current}
