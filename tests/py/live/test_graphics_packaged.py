"""Exact Graphics sources and real staged MCP loop in the selected packaged EXE."""
import json
import os
from pathlib import Path

import pytest

from python.modules.graphics.editor.skill import call
from tests.py.integration.test_graphics_stdio import Stdio, run_stdio_acceptance

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
def test_packaged_graphics_sources_skill_and_real_stdio_workflow(tmp_path):
    raw = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not raw:
        pytest.skip('Explicitly selected packaged EXE required; not acceptance')
    executable = Path(raw).resolve()
    assert executable.is_file()
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(executable))
    for source in sorted((ROOT/'python/modules/graphics').rglob('*.py')):
        if 'tests' in source.parts:
            continue
        key = source.relative_to(ROOT).as_posix()
        key = key if key in archive.toc else key.replace('/', '\\')
        assert archive.extract(key) == source.read_bytes(), key
    run_stdio_acceptance(tmp_path, executable, contend_on_advance=True, checkerboard_preview=True)
    client = Stdio(tmp_path/'project', tmp_path/'skill-state', tmp_path/'skill-mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Packaged Graphics guidance regression', version='1'))
        arguments = [dict(command='discover')]
        arguments.extend(dict(command='load', section=section) for section in ('workflow', 'tools', 'review'))
        for args in arguments:
            reply = client.rpc('tools/call', name='graphics_skill', arguments=args)
            assert not reply.get('isError'), reply
            text = next(item['text'] for item in reply['content'] if item['type'] == 'text')
            assert json.loads(text)['result'] == call(args)
    finally:
        client.close()
