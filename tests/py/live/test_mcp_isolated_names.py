"""Real project name resolution versus the opt-in, single-file compiler."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from .test_mcp_feedback import mcp, ok, physical


pytestmark = pytest.mark.needs_live


def _working_project(project):
    marker = project.parent / 'autoload-executed'
    (project / 'project.godot').write_bytes(
        b'config_version=5\n[application]\nconfig/name="Names"\nrun/main_scene="res://main.tscn"\n'
        b'[autoload]\nUserGlobal="*res://global.gd"\n')
    (project / 'score.gd').write_bytes(b'class_name Score\nextends Node\nconst VALUE = 5\n')
    (project / 'global.gd').write_bytes((
        'extends Node\nconst LEVEL = 3\nfunc _init():\n\tFileAccess.open(' +
        json.dumps(marker.as_posix()) + ', FileAccess.WRITE)\n').encode())
    (project / 'main.tscn').write_bytes(
        b'[gd_scene format=3]\n[ext_resource type="Script" path="res://main.gd" id="1"]\n'
        b'[node name="Root" type="Node"]\nscript = ExtResource("1")\n')
    (project / 'main.gd').write_bytes(
        b'extends Score\nfunc _ready():\n\tvar score: Score = Score.new()\n'
        b'\tprint("VALUE_OK ", score.VALUE * UserGlobal.LEVEL)\n\tscore.free()\n\tget_tree().quit()\n')
    # Run only the authored test project as a control, independently of MCP.
    profile = str(project.parent / 'profile')
    env = dict(os.environ)
    env.update(dict.fromkeys(('APPDATA', 'LOCALAPPDATA', 'HOME', 'XDG_DATA_HOME',
                               'XDG_CONFIG_HOME', 'XDG_CACHE_HOME'), profile))
    binary = Path(env['GODOT_AGENT_GODOT_BIN'])
    for flags in (['--import'], ['--quit-after', '5']):
        output = subprocess.check_output([binary, '--headless', '--path', project, *flags],
                                         timeout=45, cwd=project.parent, env=env, stderr=subprocess.STDOUT)
    assert b'VALUE_OK 15' in output and marker.exists(), output[-500:]
    marker.unlink()
    return marker


@pytest.mark.parametrize('mcp', [True], indirect=True)
@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                         ids=['source', 'installed-exe'])
def test_isolated_compiler_does_not_disprove_project_names(mcp):
    client, project = mcp
    marker = _working_project(project)
    reason = 'unresolved_in_isolation'
    missing = [{'kind': 'headless', 'reason': reason}]
    for source in (None, 'extends Node\nvar score: Score', 'extends Node\nfunc f():\n\treturn Score.VALUE',
                   'extends Node\nfunc f():\n\treturn UserGlobal.LEVEL',
                   'extends Node\nfunc f():\n\treturn mispelled'):
        if source:
            (project / 'probe.gd').write_bytes((source + '\n').encode())
        before = physical(project)
        path = 'res://probe.gd' if source else 'res://main.gd'
        result = ok(client, 'verify', path=path, kinds=['headless'])
        assert physical(project) == before and not marker.exists()
        assert not result['checked'] and not result['problems'] and not result['kinds'], result
        assert result['unavailable'] == missing and result['unchecked_reason'] == reason

    mixed = ok(client, 'verify', path='res://main.gd', kinds=['gd', 'headless'])
    assert mixed['checked'] and mixed['kinds'] == ['gd'] and mixed['unavailable'] == missing
    assert 'unchecked_reason' not in mixed and not marker.exists()
    for bad in ('self.missing()', 'var value: int = "text"', 'var foo = )'):
        (project / 'probe.gd').write_bytes(f'extends Node\nfunc f():\n\t{bad}\n'.encode())
        error = ok(client, 'verify', path='res://probe.gd', kinds=['headless'])
        assert error['checked'] and error['kinds'] == ['headless'] and not error['unavailable'], error
        assert 'строка 3' in error['problems'][0] and not marker.exists()
    guide = client.rpc('initialize')['instructions']
    tool = next(t for t in client.rpc('tools/list')['tools'] if t['name'] == 'verify')
    assert reason in guide and reason in tool['description']
