"""Native autoload removal stays isolated and goes through MCP confirmation."""
import json
import os
from pathlib import Path

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio
from tests.py.transfer_t1.test_write import physical


@pytest.mark.needs_live
def test_mcp_removes_only_named_autoload_without_running_project_code(tmp_path):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    if not godot.is_file():
        pytest.skip('real Godot required; skip is not acceptance')
    project, state = tmp_path / 'project', tmp_path / 'state'
    project.mkdir()
    original_registration = b'Danger="*res://danger.gd"\r\n'
    keep_registration = b'Keep="*res://keep.gd"\r\n'
    config = (b'config_version=5\r\n\r\n[application]\r\nconfig/name="Autoload removal"\r\n'
              b'\r\n[autoload]\r\n; preserve\r\n' + original_registration + keep_registration)
    (project / 'project.godot').write_bytes(config)
    marker = 'OS.get_environment("GODOT_AGENT_OVERLAY_ROOT").path_join("../../autoload-ran.marker").simplify_path()'
    dangerous = ('extends Node\nfunc _init():\n\tvar target = ' + marker + '\n'
                 '\tvar file = FileAccess.open(target, FileAccess.WRITE)\n'
                 '\tif file: file.store_string("executed")\n')
    (project / 'danger.gd').write_text(dangerous, encoding='utf-8')
    (project / 'keep.gd').write_text('extends Node\n', encoding='utf-8')
    source = physical(project)
    client = Stdio(project, state, tmp_path / 'mcp.log')

    def call(tool, **arguments):
        reply = client.rpc('tools/call', name=tool, arguments=arguments)
        return json.loads(reply['content'][0]['text'])

    def ok(tool, **arguments):
        result = call(tool, **arguments)
        assert result['ok'], result
        return result['result']

    try:
        listing = {row['name']: row for row in client.rpc('tools/list')['tools']}
        assert 'edit_project_settings' in listing['assistant_plan']['description']
        assert 'remove_autoload' in listing['assistant_plan']['description']
        denied = call('assistant_plan', operations=[{'patch_file': {
            'path': 'res://project.godot', 'search': original_registration.decode(), 'replace': ''}}])
        assert denied['kind'] == 'invalid_input'
        assert 'edit_project_settings' in denied['hint'] and 'remove_autoload' in denied['hint']
        assert physical(project) == source
        plan = ok('assistant_plan', action={'action': 'edit_project_settings', 'operations': [
            {'op': 'remove_autoload', 'name': 'Danger'}]})
        assert physical(project) == source
        assert plan['diffs'] == [{'path': 'res://project.godot',
            'before': config.decode(), 'after': config.replace(original_registration, b'').decode()}]
        assert not list(state.rglob('autoload-ran.marker'))
        receipt = ok('assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
        applied = physical(project)
        assert applied['project.godot'] == config.replace(original_registration, b'')
        assert applied['danger.gd'] == source['danger.gd'] and applied['keep.gd'] == source['keep.gd']
        assert not list(state.rglob('autoload-ran.marker'))
        undone = ok('assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
        assert undone['state'] == 'ROLLED_BACK' and physical(project) == source
        assert not list(state.rglob('autoload-ran.marker'))
    finally:
        client.close()
