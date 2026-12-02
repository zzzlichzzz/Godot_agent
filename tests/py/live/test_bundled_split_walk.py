"""The installed executable preserves native split scan order on a disposable project."""
import json
import os
import subprocess

import pytest

from tests.py.live.test_bundled_mcp_update import executable


@pytest.mark.parametrize('tool,extension', [('split_gd_scan', 'gd'), ('split_scan', 'py')])
def test_bundled_split_scan_keeps_files_before_child_directories(executable, tmp_path, tool, extension):
    project, state = tmp_path / 'проект split', tmp_path / 'external-state'
    project.mkdir()
    files = {'project.godot': b'[application]\nconfig/name="Split acceptance"\n',
             'plugin.cfg': b'[plugin]\n', 'donor.gd': b'extends Node\n', 'donor.py': b'pass\n'}
    ordered = ['b.txt', 'z.txt', 'a/note.txt', 'a/deep/ref.txt', 'b/note.txt']
    files.update({path: b'donor.gd donor.py\n' for path in ordered})
    for path, raw in files.items():
        target = project / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    messages = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2024-11-05'}},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {
            'name': tool, 'arguments': {'path': 'res://donor.' + extension}}},
    ]
    process = subprocess.run(
        [str(executable), '--mcp', '--project', str(project), '--state', str(state)],
        input=''.join(json.dumps(message) + '\n' for message in messages),
        capture_output=True, text=True, encoding='utf-8', timeout=120, env=dict(os.environ))
    assert process.returncode == 0, (process.stdout, process.stderr)
    replies = [json.loads(line) for line in process.stdout.splitlines() if line.strip()]
    assert [reply['id'] for reply in replies] == [1, 2]
    answer = json.loads(replies[1]['result']['content'][0]['text'])
    assert answer['ok'], answer
    assert [row['file'] for row in answer['result']['occurrences']] == ordered
    assert {path: (project / path).read_bytes() for path in files} == files
