"""Compare supported gd_lint findings with real Godot parser results."""
import json
import os
from pathlib import Path
import re
import subprocess

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio
from tests.py.transfer_t1.test_write import physical


pytestmark = pytest.mark.needs_live

CASES = {
    'valid_annotations.gd': (
        'extends Node\n'
        '@export var score: int = 3\n'
        '@export_range(0.0, 10.0, 0.5) var speed: float = 2.5\n'
        'var text = """first line\nsecond line"""\n'
        'func sample() -> void:\n'
        '\tvar values = {"items": [score, (2 + 3)]}\n'
    ),
    'typed_mismatch.gd': 'extends Node\nvar score: int = "wrong"\n',
    'mixed_indentation.gd': (
        'extends Node\nfunc sample() -> void:\n'
        '\tvar first = 1\n    var second = 2\n'
    ),
    'unclosed_string.gd': 'extends Node\nvar text = "unfinished\n',
    'mismatched_bracket.gd': 'extends Node\nvar values = [1, 2)\n',
}


@pytest.mark.parametrize('packaged', [False, True], ids=['source', 'installed-exe'])
def test_gd_lint_matches_godot_on_supported_cases(tmp_path, monkeypatch, packaged):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    executable = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', '')) if packaged else None
    if not godot.is_file() or (packaged and not executable.is_file()):
        pytest.skip('explicit Godot and installed EXE required; skip is not acceptance')

    project = tmp_path / 'project'
    cases_dir = project / 'cases'
    cases_dir.mkdir(parents=True)
    profile = tmp_path / 'profile'
    profile.mkdir()
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_CONFIG_HOME',
                'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'DOTNET_CLI_HOME'):
        monkeypatch.setenv(key, str(profile))
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'agent-config'))
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', str(godot))
    (project / 'project.godot').write_text(
        '[application]\nconfig/name="GDScript lint parity"\n', encoding='utf-8')
    for name, source in CASES.items():
        (cases_dir / name).write_text(source, encoding='utf-8')

    paths = [f'res://cases/{name}' for name in CASES]
    (project / 'compile_probe.gd').write_text('''extends SceneTree
func _initialize() -> void:
    for path in [
''' + ''.join(f'        "{path}",\n' for path in paths) + '''    ]:
        var script = load(path)
        var can_instantiate: bool = script is Script and script.can_instantiate()
        print("CASE_RESULT|" + path + "|" + str(can_instantiate))
    quit()
''', encoding='utf-8')

    compiled = subprocess.run(
        [str(godot), '--headless', '--path', str(project), '--script', 'res://compile_probe.gd'],
        env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', timeout=60)
    assert compiled.returncode == 0, compiled.stdout
    engine_results = {}
    diagnostics = {}
    pending = None
    for line in compiled.stdout.splitlines():
        result = re.search(r'^CASE_RESULT\|(res://cases/[^|]+)\|(true|false)$', line)
        if result:
            engine_results[result.group(1)] = result.group(2) == 'true'
            continue
        error = re.search(r'^SCRIPT ERROR: Parse Error: (.+)$', line)
        if error:
            pending = error.group(1)
            continue
        location = re.search(r'at: GDScript::reload \((res://cases/[^:]+):(\d+)\)', line)
        if location and pending:
            diagnostics.setdefault(location.group(1), []).append((int(location.group(2)), pending))
            pending = None
    assert set(engine_results) == set(paths), compiled.stdout

    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log', executable)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25', capabilities={},
                   clientInfo={'name': 'GDScript compiler parity', 'version': '1'})
        before = physical(project)
        findings = {}
        for name in CASES:
            reply = client.rpc('tools/call', name='gd_lint', arguments={
                'path': f'cases/{name}'})
            payload = json.loads(reply['content'][0]['text'])
            assert reply['isError'] is False and payload['ok'], payload
            findings[name] = payload['result']['findings']
        assert physical(project) == before
    finally:
        client.close()

    clean = {'valid_annotations.gd'}
    for name in CASES:
        path = f'res://cases/{name}'
        assert engine_results[path] is (name in clean), (name, compiled.stdout)
        assert bool(findings[name]) is (name not in clean), (name, findings[name])
    typed = findings['typed_mismatch.gd']
    assert len(typed) == 1 and typed[0]['code'] == 'type_mismatch' and typed[0]['line'] == 2
    assert any(line == 2 and 'type' in message.lower()
               for line, message in diagnostics['res://cases/typed_mismatch.gd'])
    string = findings['unclosed_string.gd']
    assert len(string) == 1 and string[0]['code'] == 'unclosed_string' and string[0]['line'] == 2
    assert any(line == 2 and 'string' in message.lower()
               for line, message in diagnostics['res://cases/unclosed_string.gd'])
    bracket = findings['mismatched_bracket.gd']
    assert len(bracket) == 1 and bracket[0]['code'] == 'mismatched_bracket' and bracket[0]['line'] == 2
    assert any(line == 2 and 'counterpart' in message.lower()
               for line, message in diagnostics['res://cases/mismatched_bracket.gd'])
    indentation = findings['mixed_indentation.gd']
    assert len(indentation) == 1 and indentation[0]['code'] == 'mixed_indentation'
    assert indentation[0]['line'] is None
    assert 'строка 3' in indentation[0]['message'] and 'строка 4' in indentation[0]['message']
    assert 'Mixed use of tabs and spaces' in indentation[0]['message']
    assert any(line in (3, 4) and 'indentation' in message.lower()
               for line, message in diagnostics['res://cases/mixed_indentation.gd'])
