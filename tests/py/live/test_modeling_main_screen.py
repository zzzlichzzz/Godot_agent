"""Actual plugin.cfg entrypoint, public main-screen API and disable/enable lifecycle."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
from tests.py.live.editor_probe import enable_probe

ROOT=Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
def test_actual_plugin_main_screen_and_reenable(tmp_path):
    godot=os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot:
        pytest.skip('requires actual Godot; skip is not main-screen acceptance')
    project=tmp_path/'project'
    addon=project/'addons/godot_agent'
    addon.mkdir(parents=True)
    shutil.copyfile(ROOT/'plugin.cfg',addon/'plugin.cfg')
    shutil.copytree(ROOT/'editor',addon/'editor',ignore=shutil.ignore_patterns('*.uid','__pycache__'))
    # No EXE/server_path/cache is installed: the offline screen must remain usable.
    assert not list(addon.rglob('*.exe')) and not list(addon.rglob('server_path.txt'))
    (project/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Modeling main-screen test"\n',encoding='utf-8')
    shutil.copyfile(ROOT/'tests/godot/modeling/main_screen.gd',project/'probe.gd')
    (project/'capture.json').write_text(json.dumps(dict(image=str(tmp_path/'main-screen.png'),
        evidence=str(tmp_path/'main-screen.json'))),encoding='utf-8')
    env=dict(os.environ,APPDATA=str(tmp_path/'roaming'),LOCALAPPDATA=str(tmp_path/'local'))
    imported=subprocess.run([godot,'--headless','--editor','--path',str(project),'--import'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,timeout=90)
    assert imported.returncode==0,imported.stdout+imported.stderr
    enable_probe(project)
    result=subprocess.run([godot,'--editor','--rendering-method','gl_compatibility',
        '--path',str(project)],capture_output=True,text=True,
        encoding='utf-8',errors='replace',env=env,timeout=60)
    output=result.stdout+result.stderr
    (tmp_path/'godot.log').write_text(output,encoding='utf-8')
    assert result.returncode==0 and 'MODELING_MAIN_SCREEN_OK' in output,output
    assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output,output
    assert 'ERROR:' not in output,output
    assert (tmp_path/'main-screen.png').stat().st_size>1000
    evidence=json.loads((tmp_path/'main-screen.json').read_text('utf-8'))
    assert evidence['single_workspace'] and evidence['reenabled']
