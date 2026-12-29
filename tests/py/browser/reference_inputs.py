"""Exact outer proof for the already committed reference-body parser correction."""
import hashlib
import json
from pathlib import Path
from tools.native_stage_revision import before_stages


ROOT = Path(__file__).resolve().parents[3]
REVISIONS = json.loads((ROOT/'fixtures/corpus/browser/runtime/attached_reference_revision.json').read_bytes())


def before_attached_reference(path, raw):
    if path not in REVISIONS:
        return raw
    raw = before_stages(path, raw)
    spec = REVISIONS[path]
    if [len(raw), hashlib.sha256(raw).hexdigest()] != spec['after']:
        raise ValueError('Unreviewed attached-reference source endpoint: '+path)
    lines = raw.decode('utf-8').splitlines(True)
    for start, end, old in reversed(spec['reverse']):
        lines[start:end] = [old]
    previous = ''.join(lines).encode('utf-8')
    if [len(previous), hashlib.sha256(previous).hexdigest()] != spec['before']:
        raise ValueError('Historical attached-reference preimage drifted: '+path)
    return previous
