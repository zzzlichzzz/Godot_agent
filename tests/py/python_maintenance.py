"""Prove historical bytes without importing or executing historical modules."""
import hashlib
import json
from pathlib import Path
from tests.py.frozen_policy_revision import before_frozen_policy
from tests.py.overlay_interface_revision import before_overlay_interface
from tests.py.browser.reference_inputs import before_attached_reference
from tests.py.mcp_release_revision import before_mcp_release
from tools.native_stage_revision import before_stages


ROOT = Path(__file__).resolve().parents[2]
REVISIONS = json.loads((ROOT / 'fixtures/corpus/runtime/python_maintenance_revision.json').read_bytes())


def before_maintenance(path, raw):
    if path in REVISIONS:
        raw = before_stages(path, raw)
    raw = before_mcp_release(path, raw)
    raw = before_attached_reference(path, raw)
    raw = before_overlay_interface(path, raw)
    raw = before_frozen_policy(path, raw)
    if path not in REVISIONS:
        return raw
    spec = REVISIONS[path]
    if [len(raw), hashlib.sha256(raw).hexdigest()] != spec['after']:
        raise ValueError('Unreviewed Python source endpoint: ' + path)
    lines = raw.decode('utf-8').splitlines(keepends=True)
    for start, end, previous in reversed(spec['reverse']):
        lines[start:end] = [previous]
    previous = ''.join(lines).encode('utf-8')
    if [len(previous), hashlib.sha256(previous).hexdigest()] != spec['before']:
        raise ValueError('Historical Python source preimage drifted: ' + path)
    return previous
