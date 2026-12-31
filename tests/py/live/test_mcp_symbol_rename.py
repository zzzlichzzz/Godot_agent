"""editing.symbol_rename: compare both plans with a mixed project's real bytes."""
import os
import subprocess

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, ok, physical


pytestmark = [pytest.mark.needs_live,
              pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                                      ids=['source', 'installed'])]
QUERY = dict(kind='function', old_name='gain_energy', new_name='collect_energy', declaration='res://actor.gd:2')
OTHER_CS = b'class Other { void gain_energy(){} void Tick(Other foo){ foo.gain_energy(); } }'
CALL = b'using Godot; class Link { void Run(Node actor){ actor.Call("gain_energy"); } }'
MEMBER = b'class Link { void Run(dynamic actor){ actor.gain_energy(); } }'


def plans(args):
    return [('write_preview', args), ('assistant_plan', dict(action=dict(action='rename_symbol', **args))),
            ('assistant_plan', dict(action=dict(action='project_command', command=dict(type='rename_symbol', **args))))]


def confirmation(plan):
    return {key: plan[key] for key in ('plan_id', 'digest')}


@pytest.fixture
def game(mcp):
    client, project = mcp
    client.rpc('initialize', protocolVersion='2025-11-25')
    (project / 'actor.gd').write_bytes(b'extends Node\r\nfunc gain_energy():\r\n\treturn 3\r\n'
                                       b'func exercise():\r\n\treturn gain_energy() + self.gain_energy()\r\n')
    (project / 'actor.gd.uid').write_bytes(b'uid://bc0srd1urk0p7\n')
    return client, project


def test_same_spelling_is_not_a_shared_binding(game, tmp_path):
    client, project = game
    (project / 'other.gd').write_bytes((project / 'actor.gd').read_bytes().replace(b'return 3', b'return 5'))
    (project / 'Other.cs').write_bytes(OTHER_CS)
    before = physical(project)
    after = dict(before)
    after['actor.gd'] = before['actor.gd'].replace(b'gain_energy', b'collect_energy')
    for allow in (True, False):
        args = dict(QUERY, allow_unverified=allow)
        for tool, request in plans(args):
            plan = ok(client, tool, **request)
            assert [d['path'] for d in plan['diffs']] == ['res://actor.gd']
            assert physical(project) == before
            if tool == 'write_preview':
                assert plan['stats']['edits'] == 3
            else:
                assert plan['diffs'][0]['after'].encode() == after['actor.gd']
                assert ok(client, 'assistant_confirm', approved=False, **confirmation(plan))['state'] == 'REJECTED'
        assert physical(project) == before
    usages = ok(client, 'usages', **QUERY)['usages']
    assert usages == ok(client, 'analyze_rename', **QUERY)['usages']
    assert [(item['line'], item['confidence']) for item in usages] == [(2, 'proven'), (5, 'proven'), (5, 'proven')]
    runner = tmp_path / 'probe.gd'
    runner.write_bytes(b'extends SceneTree\nfunc _initialize():\n'
                       b'\tvar a = load("res://actor.gd").new()\n\tvar b = load("res://other.gd").new()\n'
                       b'\tprint("VALUES:", [a.exercise(), b.exercise()])\n\ta.free()\n\tb.free()\n\tquit()\n')
    for tool, request in plans(QUERY)[:2]:
        plan = confirmation(ok(client, tool, **request))
        if tool == 'write_preview':
            receipt = ok(client, 'write_apply', **plan)
            assert ok(client, 'write_apply', **plan) == receipt
        else:
            receipt = ok(client, 'assistant_confirm', approved=True, **plan)
            assert not call(client, 'assistant_confirm', approved=True, **plan)['ok']
        assert physical(project) == after
        run = subprocess.run([os.environ['GODOT_AGENT_GODOT_BIN'], '--headless', '--path', str(project),
                              '--script', str(runner)], timeout=25, capture_output=True)
        assert run.returncode == 0 and b'VALUES:[6, 10]' in run.stdout, (run.stdout, run.stderr)
        if tool == 'write_preview':
            ok(client, 'write_rollback', entry_id=receipt['entry_id'])
        else:
            ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
        assert physical(project) == before


def test_cross_language_calls_cannot_be_authorized_as_guesses(game):
    client, project = game
    args = dict(QUERY, allow_unverified=True, mode='probable')
    for code, confidence in ((CALL, 'dynamic'), (MEMBER, 'probable'),
                             (b'class Link { void Run(', None), (b'//\xff', None)):
        (project / 'Link.cs').write_bytes(code)
        before = physical(project)
        result = call(client, 'analyze_rename', **args)
        if confidence:
            links = result['result']
            row, = [x for x in links['usages'] if x['path'] == 'res://Link.cs']
            assert row['confidence'] == confidence and row['line'] == 1
            assert 'res://Link.cs' not in links['affected_paths']
            assert any('Link.cs:1' in risk for risk in links['risks'])
        else:
            assert not result['ok'] and result['kind'] in ('invalid_input', 'unavailable'), result
            if code == b'class Link { void Run(':
                partial = ok(client, 'usages', kind='function', old_name='gain_energy',
                             declaration=QUERY['declaration'])
                assert partial['incomplete'] is True
        for name, request in plans(args):
            reply = call(client, name, **request)
            assert not reply['ok'] and reply['kind'] in ('conflict', 'invalid_input'), reply
            assert 'C#' in reply['message'] and 'result' not in reply
        assert physical(project) == before


def test_new_calls_after_preview_invalidate_both_plans(game):
    client, project = game
    for name, raw in [('Link.cs', CALL), ('Link.cs', MEMBER), ('Other.cs', b'class Incomplete {'),
                      ('child.gd', b'extends "res://actor.gd"\nfunc run():\n\tgain_energy()\n')]:
        prepared = [(tool, confirmation(ok(client, tool, **request))) for tool, request in plans(QUERY)]
        (project / name).write_bytes(raw)
        changed = physical(project)
        for tool, plan in prepared:
            result = (call(client, 'write_apply', **plan) if tool == 'write_preview' else
                      call(client, 'assistant_confirm', approved=True, **plan))
            assert not result['ok'] and result.get('kind') == 'stale_plan', result
            assert physical(project) == changed
        (project / name).unlink()
