"""Exact malformed-answer diagnostics from the real packaged MCP process."""
import json
import os
import shutil
import subprocess

import pytest

from tests.py.judge_j1.observations import CORPUS, cases
from tests.py.judge_a2.observations import snapshot
from tests.py.live.test_bundled_mcp_update import executable


@pytest.mark.parametrize('case', [case for case in cases() if case['id'] in ('broken-json', 'incomplete-ref')],
                         ids=lambda case: case['id'])
def test_packaged_judge_preserves_original_rejection(case, executable, tmp_path):
    project, state = tmp_path / 'проект judge', tmp_path / 'external-state'
    shutil.copytree(CORPUS / 'project', project)
    before = snapshot(project)
    messages = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2024-11-05'}},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {
            'name': 'judge', 'arguments': case['args']}},
    ]
    process = subprocess.run(
        [str(executable), '--mcp', '--project', str(project), '--state', str(state)],
        input=''.join(json.dumps(message) + '\n' for message in messages).encode('utf-8'),
        capture_output=True, timeout=120, env=dict(os.environ))
    stdout, stderr = process.stdout.decode('utf-8'), process.stderr.decode('utf-8')
    assert process.returncode == 0, (process.stdout, process.stderr)
    replies = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    assert [reply['id'] for reply in replies] == [1, 2]
    answer = json.loads(replies[1]['result']['content'][0]['text'])
    expected = json.loads((CORPUS / 'native' / (case['id'] + '.json')).read_text('utf-8'))
    assert answer == expected['answer']
    assert snapshot(project) == before
