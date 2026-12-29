"""Run the complete MCP freshness comparison on the native candidate."""
import os
from pathlib import Path

import pytest

from tools.maintenance_reads import compare


@pytest.mark.needs_live
def test_installed_mcp_reads_match_source(tmp_path):
    server = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', ''))
    if not server.is_file() or not Path(os.environ.get('GODOT_AGENT_GODOT_BIN', '')).is_file():
        pytest.skip('native server and Godot required; skip is not acceptance')
    report = compare(tmp_path, server.resolve())
    assert report['comparisons'] == 25
    assert set(report['ms']) == {'source', 'installed'}
