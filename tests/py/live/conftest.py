"""Fixtures shared by live tests, including imported MCP fixture helpers."""
import os
from pathlib import Path

import pytest


@pytest.fixture
def feedback_executable(request):
    if not getattr(request, 'param', False):
        return None
    executable = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', ''))
    if not executable.is_file():
        pytest.skip('explicit installed EXE required; skip is not acceptance')
    return executable
