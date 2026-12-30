"""A separate deterministic physics run supplies observations; the tool never runs it."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from .test_mcp_feedback import call, mcp, ok, physical


pytestmark = pytest.mark.needs_live
CORPUS = Path(__file__).resolve().parents[3] / 'fixtures/corpus/assistant/jump'
DATA = json.loads((CORPUS / 'cases.json').read_bytes())


def observe(project, home):
    home.mkdir()
    env = os.environ.copy()
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME'):
        env[key] = str(home)
    boot = subprocess.run([env['GODOT_AGENT_GODOT_BIN'], '--headless', '--fixed-fps', '60', '--path', str(project)],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=35,
                          encoding='utf-8', errors='replace')
    assert boot.returncode == 0 and 'ERROR:' not in boot.stdout, boot.stdout
    events, = [line.removeprefix('OBSERVED:') for line in boot.stdout.splitlines() if line.startswith('OBSERVED:')]
    return json.loads(events)


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
@pytest.mark.parametrize('name', DATA['cases'])
def test_distinguish_syntax_claims_and_observed_jumps(mcp, name):
    client, project = mcp
    case, scenario = DATA['cases'][name], DATA['scenario']
    for path in CORPUS.glob('*.txt'):
        (project / path.stem).write_bytes(path.read_bytes().replace(b'\r\n', b'\n'))
    (project / 'player.gd').write_bytes((DATA['script'] % case['condition']).encode())
    before = physical(project)
    client.rpc('initialize', protocolVersion='2025-11-25')
    checked = ok(client, 'verify', path='res://player.gd', kinds=['gd'])
    assert checked['checked'] and not checked['problems']
    answer = dict(full_text=DATA['answer'])
    plain = ok(client, 'judge', **answer)
    assert plain['acceptable'] and not plain['evidence'] and 'behavior' not in plain
    pending = ok(client, 'judge', **answer, scenario=scenario)
    assert not pending['acceptable'] and pending['behavior']['status'] == 'unverified'
    assert pending['behavior']['source'] == 'none' and pending['behavior']['next_step']
    assert physical(project) == before
    events = observe(project, project.parent / 'home')
    assert events == case['events']
    result = ok(client, 'judge', **answer, scenario=dict(scenario, observed=events))
    behavior = result['behavior']
    assert behavior['goal'] == scenario['goal'] and behavior['source'] == 'caller'
    assert behavior['status'] == case['status'] and behavior['observed'] == events
    assert [d['step'] for d in behavior['differences']] == case['difference']
    assert result['acceptable'] == (name == 'ok') and result['action'] is None
    assert result['score'] <= plain['score'] and not result['vote_eligible']
    if name != 'ok':
        step, = case['difference']
        assert scenario['steps'][step-1] in behavior['next_step']
        assert result['blocking'][-1]['category'] == 'behavior'
    assert call(client, 'judge', **answer, scenario=dict(scenario, observed=[1, 0, 1]))['kind'] == 'invalid_input'
    assert ok(client, 'judge', **answer, scenario=scenario) == pending
    assert physical(project) == before
