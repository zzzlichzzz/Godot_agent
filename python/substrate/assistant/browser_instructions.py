"""Choose the instruction prefix for a verified provider conversation."""
from hashlib import sha256
import re


def version(value):
    return value.lower() if isinstance(value,str) and re.fullmatch(r'[a-fA-F0-9]{64}',value) else None


class PanelChatStore:
    """Keep the native list projection; missing legacy evidence is not a mismatch."""
    def __init__(self, store):
        self.store = store

    def __getattr__(self, name):
        return getattr(self.store, name)

    def list_chats(self, base_dir, current_prompt_hash=None):
        current = version(current_prompt_hash)
        with self.store._lock(base_dir):
            rows = self.store.list_chats(base_dir, current)
            if any(r['prompt_stale'] for r in rows):
                saved = {c['id']:version(c.get('prompt_hash')) for c in self.store._load(base_dir) if c.get('id')}
                for row in rows:
                    if row['prompt_stale']:
                        row['prompt_stale'] = saved.get(row['id']) not in (None, current)
        return rows


def digest(text):
    return sha256(text.encode()).hexdigest()


def prefix(system, record, target, verified, local):
    current = digest(system)
    if local == (record.get('url'), current): return ''
    if not (verified and target and record.get('primed') and record.get('prompt_url', target) == target):
        return system
    delivered = version(record.get('prompt_hash'))
    if delivered == current: return ''
    # An additive protocol update need not replay the entire prompt. Prove that
    # removing exactly this one capability reconstructs the previously sent bytes.
    before, header, rest = system.partition('\nREAD actions (arguments):\n')
    for line in rest.splitlines(keepends=True) if header else ():
        if not line.startswith('- '): break
        if digest(before + header + rest.replace(line, '', 1)) == delivered:
            return 'Additional READ action (arguments):\n' + line.rstrip()
    return system
