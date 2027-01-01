"""Recover pinned native sources from reviewed edits without executing old code."""
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REVISIONS = json.loads((ROOT / 'fixtures/corpus/runtime/native_stage_revision.json').read_bytes())
MODULARITY = json.loads((ROOT / 'fixtures/corpus/runtime/modularity_revision.json').read_bytes())

# 77ebc398 added one guard against unrelated declarations and self-calls.
# Its parent is exactly the input of the existing A3 stage proof.
RENAME_PATH = 'python/substrate/code_intel/symbol_refactor_part3.py'
RENAME_GUARD = {
    'after': [34580, 'c9cc04aae6743261923d93fe16c62a0037593264ea4790b6ef60da83e2cf07b1'],
    'reverse': [(303, 315, '')],
    'before': REVISIONS['stages'][RENAME_PATH]['after'],
}


def _restore(path, raw, spec):
    if [len(raw), sha256(raw).hexdigest()] != spec['after']:
        raise ValueError('Unreviewed native stage endpoint: ' + path)
    lines = raw.decode('utf-8').splitlines(keepends=True)
    for start, end, old in reversed(spec['reverse']):
        lines[start:end] = [old]
    previous = ''.join(lines).encode('utf-8')
    if [len(previous), sha256(previous).hexdigest()] != spec['before']:
        raise ValueError('Native stage preimage drifted: ' + path)
    return previous


def before_modularity(path, raw):
    spec = MODULARITY.get(path)
    return raw if spec is None else _restore(path, raw, spec)


def before_stages(path, raw):
    if path == RENAME_PATH:
        raw = _restore(path, raw, RENAME_GUARD)
    raw = before_modularity(path, raw)
    spec = REVISIONS['stages'].get(path)
    return raw if spec is None else _restore(path, raw, spec)


def before_file_transfers(path, raw):
    """A2 predates both the directory refactor and C# reference tracking."""
    raw = before_stages(path, raw)
    spec = REVISIONS['transfers'].get(path)
    return raw if spec is None else _restore(path, raw, spec)
