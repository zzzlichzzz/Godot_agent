"""Explicit Godot 4.8 .NET test: run only the generated fixture on disposable copies."""
import os
from pathlib import Path
import shutil
import subprocess
from xml.sax.saxutils import quoteattr

import pytest

from .test_mcp_gameplay_links import moved_game


def play(game, copy, folder):
    editor = Path(os.environ['GODOT_AGENT_GODOT_BIN']).resolve(strict=True)
    packages = editor.parent / 'GodotSharp/Tools/nupkgs'
    assert (packages / 'Godot.NET.Sdk.4.8.0.nupkg').is_file()
    shutil.copytree(game, copy)
    (copy / 'NuGet.Config').write_text('<configuration><packageSources><clear/><add key="godot" value='
                                     + quoteattr(str(packages)) + '/></packageSources></configuration>', encoding='utf-8')
    home = copy.parent / ('home-' + folder)
    home.mkdir()
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
               DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1', NUGET_PACKAGES=str(home / 'packages'),
               NUGET_HTTP_CACHE_PATH=str(home / 'http'))
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'DOTNET_CLI_HOME',
                'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME'):
        env[key] = str(home)

    def run(*command, success=True):
        result = subprocess.run(command, cwd=copy, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding='utf-8', errors='replace', timeout=120)
        assert (result.returncode == 0) == success, result.stdout[-2000:]
        return result.stdout

    assert run('dotnet', '--version').strip().startswith('10.0.')
    build = ('dotnet', 'build', 'Game.csproj', '-c', 'Debug', '--disable-build-servers', '-v:q',
             '-p:NuGetAudit=false', '-p:UseSharedCompilation=false')
    run(*build)
    path = f'{folder}/Hero.cs'
    imported = run(str(editor), '--headless', '--path', str(copy), '--import')
    assert (copy / (path + '.uid')).read_bytes() == (game / (path + '.uid')).read_bytes()
    output = run(str(editor), '--headless', '--path', str(copy), '--quit-after', '4')
    assert 'Godot Engine v4.8.stable.mono' in output
    assert not any(m in imported + output for m in ('ERROR:', 'EXCEPTION:', 'invalid UID'))
    for line in ('TYPE=Hero PART=1 ABS=True', 'BOOST=8/3', 'UID_PATH=res://' + path):
        assert output.splitlines().count(line) == 1, output
    if folder == 'Moved':
        hero = copy / path
        hero.write_bytes(hero.read_bytes().replace(b'a + b;', b'a + MissingBoostValue;'))
        failed = run(*build, success=False)
        assert 'Hero.cs(4,43): error CS0103' in failed and 'MissingBoostValue' in failed, failed


@pytest.mark.needs_live
@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_debug_build_calls_overloads_and_resolves_moved_uid(tmp_path, monkeypatch, feedback_executable):
    with moved_game(tmp_path, monkeypatch, feedback_executable) as game:
        play(game, tmp_path / 'moved', 'Moved')
    play(game, tmp_path / 'restored', 'Scripts')
