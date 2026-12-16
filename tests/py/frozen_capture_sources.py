"""Read exact proven historical bytes without requiring Git ancestry or network.

Every preimage is reconstructed by the existing endpoint-checked outer proof.
Capture tools still check the independent frozen pins before accepting it. The
historical scene extractor is already shipped byte-for-byte in the substrate.
This reader never executes current format-parser code to manufacture goldens.
"""
import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BASE = '1191f893685708db0c8d7ec7f9deab0b3403f2bd'
REFERENCE = 'ba0535d4dec43c32750e601a6ca86e377abc6af3'
REFERENCE_PATH = 'godot_agent/python/godot_tools/scene_deps.py'
REFERENCE_PIN = (19866, 'dbd502afeca7fa2fe97d49a995438c551d313d1713e6591865ab2bf3b053067b')
RESPONSIVENESS = '831e6a5eb995d2a396d15eee32b9aabf77fe843e'
SERVER_LAUNCH = '6c2ad1dfc7fb3a21e0e0fdfcfaba2ccaf5ba7e37'
UPDATER = '37cd694b4e47bc2cdd2399752998f0a4cd62142a'
MCP_RELEASE = '55523866711fffe2280c139554e46fe717792108'


def read_source(commit, path):
    from tests.py.browser.reference_inputs import before_attached_reference
    from tests.py.mcp_release_revision import REVISIONS, before_mcp_release
    from tests.py.panel_tf.source_inputs import (
        before_release_workflow, before_responsiveness, before_server_launch, before_updater)

    if (commit, path) == (REFERENCE, REFERENCE_PATH):
        raw = (ROOT/'python/substrate/scene/scene_deps.py').read_bytes()
        if (len(raw), hashlib.sha256(raw).hexdigest()) != REFERENCE_PIN:
            raise ValueError('Independent reference differs from frozen pin')
        return raw
    readers = {
        MCP_RELEASE: dict.fromkeys(REVISIONS, before_mcp_release),
        BASE: {
            'python/substrate/llm/parsers/parser_base.py': before_attached_reference,
            'editor/core/structural_overlay.gd': before_release_workflow,
            'editor/native/agent_panel_part2.gd': before_release_workflow,
        },
        RESPONSIVENESS: dict.fromkeys((
            'editor/native/'+name+'.gd' for name in (
                'agent_entry', 'agent_panel', 'agent_panel_part1',
                'agent_panel_part3', 'agent_updater')), before_responsiveness),
        SERVER_LAUNCH: dict.fromkeys((
            'editor/native/'+name+'.gd' for name in (
                'agent_panel_part3', 'agent_server_link', 'agent_navigation_link')),
            before_server_launch),
        UPDATER: dict.fromkeys((
            'editor/native/'+name+'.gd' for name in (
                'agent_locale', 'agent_panel_part4', 'agent_updater', 'agent_update_launch')),
            before_updater),
    }
    reverse = readers.get(commit, {}).get(path)
    if reverse is None:
        raise ValueError('Historical source is outside the frozen capture set')
    return reverse(path, (ROOT/path).read_bytes())
