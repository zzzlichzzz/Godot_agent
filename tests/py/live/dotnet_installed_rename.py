"""Explicit Godot 4.8 .NET acceptance on a generated game and the installed server."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
from xml.sax.saxutils import quoteattr

import pytest

from tests.py.live.test_mcp_feedback import call, ok
from tests.py.live.test_scene_plan_plugins import ROOT, Stdio, physical
from tests.py.security.test_csharp_transfer import RENAME, SCRIPT, decision, populate


def _game(project):
    project.mkdir()
    populate(project)
    (project / 'project.godot').write_bytes(b'''config_version=5
[application]
config/name="Game"
config/features=PackedStringArray("4.8", "C#")
run/main_scene="res://Main.tscn"
[dotnet]
project/assembly_name="Game"
''')
    ready = (b'    public override void _Ready() => GD.Print("TYPE=", GetType().Name, '
             b'" PART=", Id, " ABS=", Ref() != null);\r\n')
    (project / 'Scripts/Hero.cs').write_bytes(SCRIPT.removesuffix(b'}\r\n') + ready + b'}\r\n')
    (project / 'Caller.cs').write_bytes(b'''using Godot;
public partial class Caller : Node {
    public override void _Ready() => GD.Print("QUAL=", global::Hero.Id, " OTHER=", Other.Hero.Id,
        " REL=", ResourceLoader.Load<Script>(@"Scripts/Hero.cs") != null);
}
namespace Other { public class Hero { public static int Id => 2; } }
''')
    (project / 'Main.tscn').write_bytes(b'''[gd_scene format=3]
[ext_resource type="Script" path="res://Caller.cs" id="1"]
[ext_resource type="Script" path="res://Scripts/Hero.cs" id="2"]
[node name="Root" type="Node"]
script = ExtResource("1")
[node name="Child" type="Node" parent="."]
script = ExtResource("2")
''')


def _renamed(before):
    expected = before.copy()
    expected['Scripts/Champion.cs.uid'] = expected.pop('Scripts/Hero.cs.uid')
    expected['Scripts/Champion.cs'] = expected.pop('Scripts/Hero.cs').replace(
        b'Hero', b'Champion').replace(b'// Champion', b'// Hero')
    expected['Scripts/Extra.cs'] = before['Scripts/Extra.cs'].replace(b'class Hero', b'class Champion')
    for name in ('Caller.cs', 'Main.tscn', 'caller.gd'):
        expected[name] = before[name].replace(b'Scripts/Hero.cs', b'Scripts/Champion.cs').replace(
            b'global::Hero', b'global::Champion')
    return expected


@contextmanager
def _server(tmp_path, project, name):
    binary = Path(os.environ['GODOT_AGENT_TEST_SERVER_EXE']).resolve(strict=True)
    expected = 'godot_agent_server.exe' if os.name == 'nt' else 'godot_agent_server'
    assert binary == ROOT / 'python' / 'dist' / expected
    client = Stdio(project, tmp_path / 'state', tmp_path / name, binary)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25')
        yield client
    finally:
        client.close()


def _play(project, copy, name):
    # Never let build outputs or Godot imports enter the rollback comparison.
    shutil.copytree(project, copy)
    editor = Path(os.environ['GODOT_AGENT_GODOT_BIN']).resolve(strict=True)
    packages = editor.parent / 'GodotSharp/Tools/nupkgs'
    assert (packages / 'Godot.NET.Sdk.4.8.0.nupkg').is_file()
    (copy / 'NuGet.Config').write_text(
        '<configuration><packageSources><clear/><add key="godot" value='
        + quoteattr(str(packages)) + '/></packageSources></configuration>', encoding='utf-8')
    home = copy.parent / ('home-' + name)
    home.mkdir()
    env = dict(os.environ, NUGET_PACKAGES=str(home / 'packages'), NUGET_HTTP_CACHE_PATH=str(home / 'http'),
               DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
               DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1')
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'DOTNET_CLI_HOME',
                'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME'):
        env[key] = str(home)

    def run(*command):
        result = subprocess.run(command, env=env, cwd=copy, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding='utf-8', errors='replace', timeout=120)
        assert result.returncode == 0, result.stdout[-2400:]
        return result.stdout

    assert run('dotnet', '--version').strip().startswith('10.0.')
    run('dotnet', 'build', 'Game.csproj', '--disable-build-servers', '-v:q', '-p:NuGetAudit=false',
        '-p:UseSharedCompilation=false')
    output = run(str(editor), '--headless', '--path', str(copy), '--quit-after', '4')
    assert 'Godot Engine v4.8.stable.mono' in output, output
    assert not any(marker in output for marker in ('ERROR:', 'EXCEPTION:')), output
    markers = [f'TYPE={name} PART=1 ABS=True', 'QUAL=1 OTHER=2 REL=True']
    for marker in markers:
        assert output.splitlines().count(marker) == 1, output
        print(marker)


@pytest.mark.needs_live
def test_installed_rename_runs_game_and_rejects_conflicting_rollback(tmp_path, monkeypatch):
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    monkeypatch.delenv('GODOT_AGENT_MCP_EDITOR_STATE', raising=False)
    project = tmp_path / 'project'
    _game(project)
    before = physical(project)
    expected = _renamed(before)
    with _server(tmp_path, project, 'first.log') as client:
        plan = ok(client, 'assistant_plan', action=RENAME)
        assert physical(project) == before
        diffs = {p: expected[p].decode() if p in expected else None
                 for p in before.keys() | expected.keys() if before.get(p) != expected.get(p)}
        assert len(plan['diffs']) == len(diffs)
        assert {row['path'][6:]: row['after'] for row in plan['diffs']} == diffs
        applied = ok(client, 'assistant_confirm', **decision(plan))
        assert physical(project) == expected
    _play(project, tmp_path / 'applied', 'Champion')
    undo = dict(plan_id=plan['plan_id'], entry_id=applied['entry_id'])
    with _server(tmp_path, project, 'restart.log') as client:
        extra = project / 'Scripts/Extra.cs'
        extra.write_bytes(expected['Scripts/Extra.cs'] + b'// external\n')
        changed = physical(project)
        assert call(client, 'assistant_rollback', **undo)['kind'] == 'conflict'
        assert physical(project) == changed
        extra.write_bytes(expected['Scripts/Extra.cs'])
        ok(client, 'assistant_rollback', **undo)
        assert physical(project) == before
    _play(project, tmp_path / 'restored', 'Hero')
