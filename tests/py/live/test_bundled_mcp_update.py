"""Actual frozen entry paths, outside the working project and without network."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from tests.py.security.test_addon_update_store import deployment, prepared, tree


@pytest.fixture
def executable(tmp_path):
    source = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', ''))
    if not source.is_file():
        pytest.skip('Set GODOT_AGENT_TEST_SERVER_EXE to a verified packaged candidate')
    target = tmp_path / ('installed-helper.exe' if os.name == 'nt' else 'installed-helper')
    shutil.copy2(source, target)
    if os.name != 'nt':
        target.chmod(0o700)
    return target


def test_bundled_update_applies_and_rolls_back_without_running_archive(executable, deployment):
    addon, store, _ = deployment
    before = tree(addon)
    _, store, digest = prepared(deployment)
    for operation in ('apply', 'rollback'):
        command = [str(executable), '--agent-update', operation, '--addon', str(addon),
                   '--job', str(store.job), '--digest', digest, '--approved']
        process = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', timeout=90)
        assert process.returncode == 0, (process.stdout, process.stderr)
        result = json.loads((store.job / 'result.json').read_text(encoding='utf-8'))
        assert result['ok']
        assert (addon / 'README.md').read_bytes() == (b'new\r\n' if operation == 'apply' else b'old\r\n')
    assert tree(addon) == before


def test_bundled_mcp_starts_and_only_previews(executable, tmp_path):
    project, state = tmp_path / 'mcp game', tmp_path / 'external-mcp-state'
    project.mkdir()
    (project / 'project.godot').write_text('[application]\nconfig/name="MCP packaged"\n', encoding='utf-8')
    nested = project / 'nested'
    nested.mkdir()
    (nested / 'syntax_fixture.py').write_bytes(b'\ndef bad(:\n')
    outside = tmp_path / 'outside-private.gd'
    outside.write_bytes(b'packaged outside sentinel\n')
    before = tree(project)
    messages = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2024-11-05'}},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
        {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'assistant_plan', 'arguments': {
            'action': {'action': 'create_file', 'path': 'res://new.txt', 'content': 'preview only'}}}},
        {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {'name': 'verify', 'arguments': {
            'path': 'res://nested/syntax_fixture.py'}}},
        {'jsonrpc': '2.0', 'id': 5, 'method': 'tools/call', 'params': {'name': 'read', 'arguments': {
            'path': 'res://nested\\syntax_fixture.py'}}},
        {'jsonrpc': '2.0', 'id': 6, 'method': 'tools/call', 'params': {'name': 'read', 'arguments': {
            'path': 'res://..\\outside-private.gd'}}},
        {'jsonrpc': '2.0', 'id': 7, 'method': 'tools/call', 'params': {'name': 'read', 'arguments': {
            'path': 'C:/outside-private.gd'}}},
        {'jsonrpc': '2.0', 'id': 8, 'method': 'tools/call', 'params': {'name': 'read', 'arguments': {
            'path': 'res://C:/outside-private.gd'}}},
    ]
    process = subprocess.run([str(executable), '--mcp', '--project', str(project), '--state', str(state)],
                             input=''.join(json.dumps(m) + '\n' for m in messages), capture_output=True,
                             text=True, encoding='utf-8', timeout=120)
    assert process.returncode == 0, process.stderr
    replies = [json.loads(line) for line in process.stdout.splitlines() if line.strip()]
    assert [r['id'] for r in replies] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert replies[1]['result']['tools']
    preview = json.loads(replies[2]['result']['content'][0]['text'])
    assert preview['ok'] and preview['result']['diffs'][0]['after'] == 'preview only'
    checked = json.loads(replies[3]['result']['content'][0]['text'])
    assert checked['ok'] and checked['result']['checked'] is True, checked
    assert checked['result']['problems'] == [
        'python syntax: invalid syntax (res://nested/syntax_fixture.py, line 2)'], checked
    read = json.loads(replies[4]['result']['content'][0]['text'])
    assert read['ok'] and read['result']['path'] == 'res://nested/syntax_fixture.py', read
    assert read['result']['content'] == '\ndef bad(:\n', read
    denied = json.loads(replies[5]['result']['content'][0]['text'])
    assert denied['ok'] is False and denied.get('kind') == 'denied', denied
    drive_denied = json.loads(replies[6]['result']['content'][0]['text'])
    assert drive_denied['ok'] is False and drive_denied.get('kind') == 'invalid_input', drive_denied
    assert drive_denied['message'] == 'Путь должен быть res:// без NUL', drive_denied
    resource_drive = json.loads(replies[7]['result']['content'][0]['text'])
    assert resource_drive['ok'] is False and resource_drive.get('kind') == 'invalid_input', resource_drive
    assert resource_drive['message'] == 'Абсолютный путь запрещён', resource_drive
    assert 'packaged outside sentinel' not in process.stdout
    assert outside.read_bytes() == b'packaged outside sentinel\n'
    assert tree(project) == before
