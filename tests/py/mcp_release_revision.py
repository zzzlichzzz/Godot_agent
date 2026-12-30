"""Exact outer MCP source proof; all older source pins stay unchanged."""
import hashlib
import json
from pathlib import Path
from tests.py.release_0121_revision import BOOTSTRAP, SCENE, SPATIAL, before_0121


ROOT = Path(__file__).resolve().parents[2]
REVISIONS = json.loads((ROOT / 'fixtures/corpus/runtime/mcp_release_revision.json').read_bytes())
DIAGNOSTICS = json.loads((ROOT / 'fixtures/corpus/runtime/mcp_diagnostics_revision.json').read_bytes())
INSTRUCTIONS = json.loads((ROOT / 'fixtures/corpus/runtime/mcp_instructions_revision.json').read_bytes())
PANEL_REFACTOR = json.loads((ROOT / 'fixtures/corpus/scene_model/panel_refactor_revision.json').read_bytes())
PANEL_HISTORY = json.loads((ROOT / 'fixtures/corpus/scene_model/panel_history_revision.json').read_bytes())
PANEL_REQUESTS = json.loads((ROOT / 'fixtures/corpus/scene_model/panel_requests_revision.json').read_bytes())
PANEL_REPLIES = json.loads((ROOT / 'fixtures/corpus/scene_model/panel_replies_revision.json').read_bytes())
PANEL_PENDING = json.loads((ROOT / 'fixtures/corpus/scene_model/panel_pending_revision.json').read_bytes())
INSTRUCTION_UPDATE = json.loads((ROOT / 'fixtures/corpus/scene_model/instruction_update_revision.json').read_bytes())


def before_mcp_release(path, raw):
    return _before_mcp_release(path, raw, include_panel=True)


def before_mcp_release_after_panel(path, raw):
    """Continue the exact source chain after its caller has reversed panel refactoring."""
    return _before_mcp_release(path, raw, include_panel=False)


def _before_mcp_release(path, raw, *, include_panel):
    return _reverse(REVISIONS, path, before_diagnostics(path, raw,
        include_panel=include_panel))


def before_instructions(path, raw):
    return _reverse(INSTRUCTIONS, path, raw)


def before_panel_refactor(path, raw):
    raw = _reverse(INSTRUCTION_UPDATE, path, raw)
    raw = _reverse(PANEL_PENDING, path, raw)
    raw = _reverse(PANEL_REPLIES, path, raw)
    raw = _reverse(PANEL_REQUESTS, path, raw)
    raw = _reverse(PANEL_REFACTOR, path, raw)
    return _reverse(PANEL_HISTORY, path, raw)


def before_diagnostics(path, raw, *, include_panel=True):
    if include_panel:
        raw = before_panel_refactor(path, raw)
    raw = before_instructions(path, raw)
    if path in (BOOTSTRAP, SCENE, SPATIAL):
        raw = before_0121(path, raw)
    return _reverse(DIAGNOSTICS, path, raw)


def _reverse(revisions, path, raw):
    if path not in revisions:
        return raw
    spec = revisions[path]
    if [len(raw), hashlib.sha256(raw).hexdigest()] != spec['after']:
        raise ValueError('Unreviewed MCP source endpoint: ' + path)
    lines = raw.decode('utf-8').splitlines(keepends=True)
    for start, end, previous in reversed(spec['reverse']):
        lines[start:end] = [previous]
    previous = ''.join(lines).encode('utf-8')
    if [len(previous), hashlib.sha256(previous).hexdigest()] != spec['before']:
        raise ValueError('Historical MCP source preimage drifted: ' + path)
    return previous
