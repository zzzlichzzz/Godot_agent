"""Explicit profile: Godot 4.8 .NET, its offline packages and .NET 10 SDK."""
import os
import subprocess
from pathlib import Path
from xml.sax.saxutils import quoteattr

import pytest

from tests.py.live.test_mcp_diagnostics import Stdio, _fixture, _wait, ok

SOURCE = '''using Godot;
public partial class Probe : Node {
    public override void _Ready() {
        GD.Print("CS_PRINT_LOCAL");
        GD.PushWarning("CS_WARNING");
        GD.PushError("CS_ERROR");
        try { throw new System.InvalidOperationException("CS_EXCEPTION token=hidden_canary"); }
        finally { GD.Print("CS_THROW_CONFIRMED"); }
    }
}
'''


def _project(root, packages):
    _fixture(root)
    for name in ('main.gd', 'broken.gd', 'parse.gd', 'second.gd', 'parse.tscn', 'second.tscn', 'editor_fixture.gd'):
        (root / name).unlink()
    (root / 'NuGet.Config').write_text('<configuration><packageSources><clear/><add key="godot" value='
        + quoteattr(str(packages)) + '/></packageSources></configuration>', encoding='utf-8')
    (root / 'Probe.csproj').write_bytes(b'''<Project Sdk="Godot.NET.Sdk/4.8.0"><PropertyGroup>
<TargetFramework>net10.0</TargetFramework><EnableDynamicLoading>true</EnableDynamicLoading>
<NuGetAudit>false</NuGetAudit></PropertyGroup></Project>''')
    cfg = root / 'project.godot'
    cfg.write_bytes(cfg.read_bytes().replace(b'MCP diagnostics fixture', b'Probe').replace(b'[rendering]',
        b'config/features=PackedStringArray("4.8", "C#")\n[dotnet]\nproject/assembly_name="Probe"\n[rendering]'))
    (root / 'main.tscn').write_bytes(b'''[gd_scene load_steps=2 format=3]
[ext_resource type="Script" path="res://Probe.cs" id="1"]
[node name="Probe" type="Node"]
script = ExtResource("1")
''')
    (root / 'Probe.cs').write_bytes(SOURCE.encode())
    for args in (['new', 'sln', '--format', 'sln', '-n', 'Probe'], ['sln', 'Probe.sln', 'add', 'Probe.csproj'],
                 ['build', 'Probe.sln', '--disable-build-servers', '-v:q']):
        subprocess.run(['dotnet', *args], cwd=root, check=True, timeout=60)


@pytest.mark.needs_live
def test_managed_exception_and_latest_editor_build(tmp_path, monkeypatch):
    godot = Path(os.environ['GODOT_AGENT_GODOT_BIN'])
    packages = godot.parent / 'GodotSharp/Tools/nupkgs'
    assert (packages / 'Godot.NET.Sdk.4.8.0.nupkg').is_file()
    project, home, exchange = (tmp_path / name for name in ('Test Game', 'home', 'exchange'))
    home.mkdir()
    exchange.mkdir()
    action, log, game = (tmp_path / name for name in ('action.txt', 'editor.log', 'game.log'))
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME', 'XDG_CONFIG_HOME',
                'XDG_CACHE_HOME', 'DOTNET_CLI_HOME'):
        monkeypatch.setenv(key, str(home))
    for key, value in dict(GODOT_AGENT_MCP_EDITOR_STATE=exchange, GODOT_AGENT_MCP_DIAGNOSTICS='1',
            GODOT_AGENT_CONFIG_DIR=tmp_path / 'config', GODOT_AGENT_DIAGNOSTICS_TEST_ACTION=action,
            GODOT_AGENT_DIAGNOSTICS_TEST_GAME_LOG=game, NUGET_PACKAGES=home / 'packages',
            DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1',
            UseSharedCompilation='false').items():
        monkeypatch.setenv(key, str(value))
    _project(project, packages)
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log',
                   executable=os.environ.get('GODOT_AGENT_TEST_SERVER_EXE'))
    editor = subprocess.Popen([godot, '--headless', '--editor', '--path', project, '--log-file', log,
                               'res://main.tscn'], cwd=tmp_path, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def text(path):
        return path.read_text(encoding='utf-8', errors='replace') if path.exists() else ''

    def snapshot():
        return ok(client, 'context', sections=['diagnostics'])['sections']['diagnostics']

    try:
        _wait(lambda: 'DIAGNOSTICS_EDITOR_READY' in text(log), editor, log, 'Editor not ready')
        assert 'diagnostics' not in ok(client, 'context')['sections']
        action.write_text('main')
        _wait(lambda: 'CS_THROW_CONFIRMED' in text(game), editor, log, 'Exception not thrown')
        _wait(lambda: 'CS_ERROR' in str(snapshot()), editor, log, 'Missing GD.PushError')
        action.write_text('stop')
        _wait(lambda: snapshot()['runtime']['status'] == 'stopped', editor, log, 'Game did not stop')
        runtime = snapshot()
        script = project / 'Probe.cs'
        script.write_bytes(SOURCE.replace('GD.Print', 'GD.MissingCsMethodProbe', 1).encode())
        action.write_text('main')
        _wait(lambda: 'An EditorPlugin build callback failed' in text(log) and any(
            'CS0117' in text(f) for f in home.rglob('msbuild_issues.csv')), editor, log, 'Build did not fail')
        failed = snapshot()
        assert 'CS_EXCEPTION' in str(runtime) and 'CS0117' in str(failed), (runtime, failed)
        assert failed['dotnet_build'] == 'report' and failed['runtime']['status'] == 'stopped'
        assert 'CS_WARNING' in str(runtime) and 'CS_PRINT_LOCAL' not in str(runtime)
        assert 'hidden_canary' not in str(failed) and 'hidden_canary' not in str(runtime)
        exc, = [i for i in runtime['items'] if 'InvalidOperationException' in i['message']]
        assert exc['source'] == 'runtime' and exc['kind'] == 'script_error'
        assert exc['location']['path'] == 'res://Probe.cs' and exc['location']['line'] == 7
        assert exc['stack'] == [exc['location']]
        issue, = [i for i in failed['items'] if 'CS0117' in i['message']]
        assert issue['source'] == 'editor' and issue['kind'] == 'error' and 'MissingCsMethodProbe' in issue['message']
        assert issue['location']['path'] == 'res://Probe.cs' and issue['location']['line'] == 4
        action.write_text('idle')
        _wait(lambda: 'DIAGNOSTICS_ACTION idle' in text(log), editor, log, 'Editor did not settle')
        corrected = b'#warning CS_FIXED_WARNING\nusing Godot;\npublic partial class Probe : Node {}\n'
        script.write_bytes(corrected)
        action.write_text('main')
        # Editor build callbacks can block the mailbox longer than its 1.5 s deadline.
        _wait(lambda: text(log).count('DIAGNOSTICS_LAUNCH') == 2, editor, log, 'Rebuild failed')
        _wait(lambda: snapshot()['runtime']['status'] == 'capturing', editor, log, 'Corrected scene did not start')
        fixed = snapshot()
        assert fixed['dotnet_build'] == 'report' and fixed['revision'] != failed['revision']
        assert 'CS0117' not in str(fixed) and 'CS_EXCEPTION' not in str(fixed)
        assert any(i['kind'] == 'warning' and 'CS1030' in i['message'] for i in fixed['items'])
        assert script.read_bytes() == corrected
        action.write_text('stop')
        _wait(lambda: snapshot()['runtime']['status'] == 'stopped', editor, log, 'Second run did not stop')
    finally:
        action.write_text('quit')
        try:
            editor.wait(timeout=12)
        except subprocess.TimeoutExpired:
            editor.terminate()
            editor.wait(timeout=8)
        client.close()
