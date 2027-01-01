"""Byte-verified deltas for the librarian's ephemeral, policy-filtered read tree."""
import os
from pathlib import Path

from python.kernel.text import normalize_newlines


class SupplementalScripts:
    """C# is outside the native index. Retain permitted bytes for this question only."""

    max_chars = 200000
    max_bytes = 4 * max_chars + 3  # UTF-8 including a possible BOM; checked by FileAccess before reading.

    def __init__(self, index, match):
        self.excluded = index.SKIP_DIRS | {'bin', 'obj'}
        self.limit = index.MAX_FILES
        self.match = match
        self.files = []
        self.incomplete = False

    def accept(self, rel):
        return (rel.lower().endswith('.cs') and (not self.match or self.match(rel)) and
                not any(p.startswith('.') or p.casefold() in self.excluded for p in rel.split('/')))

    @property
    def full(self):
        return len(self.files) >= self.limit

    def add(self, rel, raw):
        self.files.append((rel, raw))

    def scripts(self, count):
        for rel, raw in self.files[:count]:
            try:
                text = normalize_newlines(raw.decode('utf-8-sig')) if raw is not None else None
            except UnicodeDecodeError:
                text = None
            yield rel, text if text is not None and len(text) <= self.max_chars and '\x00' not in text else None


def refresh(root, previous, snapshot_digests, with_index=False):
    """Use the current Godot read, including when the source size and mtime stayed equal."""
    from . import ml_project_index as index

    root = os.path.abspath(root)
    old = previous.get('files', {}) if previous.get('root') == root else {}
    current = {}
    for rel, digest in snapshot_digests.items():
        path = Path(root) / rel
        if path.suffix.lower() not in index.EXTS:
            continue
        stamp = path.stat()
        before = old.get(rel)
        # Preserve the snapshot mtime for the periodic rebuild only after byte equality.
        if before and before[0] == digest:
            os.utime(path, ns=(stamp.st_atime_ns, before[1]))
            current[rel] = before
        else:
            current[rel] = (digest, stamp.st_mtime_ns)
    # Preserve search()'s periodic rebuild behavior while handing its already
    # filtered view to the reader below. The prior implementation loaded this
    # same index again for MAP search and once more for truncation metadata.
    data = index._load_index(root)
    if data.get('root') != root:
        index.build_index(root)
        data = index._load_index(root, auto_build=False)
    else:
        changed = sorted(rel for rel, value in current.items()
                         if rel not in old or old[rel][0] != value[0])
        known = set(old) | {item['path'] for item in data.get('files', [])
                            if isinstance(item, dict) and isinstance(item.get('path'), str)}
        deleted = sorted(known - set(current))
        if changed or deleted:
            if not index.update_entries(root, changed, deleted):
                index.build_index(root)
            data = index._load_index(root, auto_build=False)
    state = {'root': root, 'files': current}
    return (state, data) if with_index else state
