"""Mixed-language renames: consent, native panel preview and effect ordering."""
import json

import pytest

from tests.py.panel_tf.conftest import http_client, isolated_chat_native_generation, extra_aliases
from tests.py.transfer_t1.test_write import client, physical, ok
from tests.py.transfer_t1.write_composition import build_agent, default_ports


RENAME = dict(old_path='res://hero.gd', new_path='res://champion.gd', update_references=True)
CALLER = b'using Godot;\r\nclass Probe { void Use() { GD.Load<Script>("res://hero.gd"); } }\r\n'


def test_http_file_preview_and_confirmation_include_the_same_csharp_patch(http_client):
    http, _, project, _, headers = http_client
    caller = project / 'Caller.CS'
    caller.write_bytes(CALLER)
    before = physical(project)
    prefix = '/project/refactor/file/'
    response = http.post(prefix + 'preview', json=RENAME, headers=headers)
    assert response.status_code == 200, response.get_json()
    data = response.get_json()
    assert data['pending_confirmation'] and physical(project) == before
    uri = 'res://Caller.CS'
    assert uri in data['prepared']['affected_paths']
    native, = [diff for diff in data['prepared']['diffs'] if diff['path'] == uri]
    assert native['action'] == 'patch_file' and 'champion.gd' in str(native['lines'])
    expected = CALLER.replace(b'hero.gd', b'champion.gd')
    assert dict(path=uri, before=CALLER.decode(), after=expected.decode()) in data['preview']['diffs']
    applied = http.post(prefix + 'apply', json=RENAME, headers=headers)
    assert applied.status_code == 200 and uri in applied.json['changed_paths']
    assert caller.read_bytes() == expected
    assert http.post('/chat/rollback', json={}, headers=headers).status_code == 200
    assert physical(project) == before


@pytest.mark.parametrize('raw', [b'\xff', b'class C {', CALLER.replace(b'"res://hero.gd"', b'path')])
def test_http_incomplete_csharp_scan_returns_a_reason_before_plan(http_client, raw):
    http, _, project, state, headers = http_client
    (project / 'Bad.cs').write_bytes(raw)
    before = physical(project)
    response = http.post('/project/refactor/file/preview', json=RENAME, headers=headers)
    assert response.status_code == 400 and response.json['kind'] == 'invalid_input', response.get_json()
    assert 'res://Bad.cs' in response.json['error'] and str(project) not in response.json['error']
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))


def test_csharp_reference_patch_uses_same_journal_before_each_effect(client, monkeypatch):
    _, project, state = client
    (project / 'Caller.cs').write_bytes(CALLER)
    ignored = project / 'addons' / 'restricted'
    ignored.mkdir(parents=True)
    (ignored / 'Other.cs').write_bytes(b'\xff')
    initial = physical(project)
    ports = default_ports(project, 'cli', state_dir=state)
    agent = build_agent(project, profile='cli', state_dir=state, ports=ports)
    plan = ok(agent, 'assistant_plan', dict(action=dict(action='rename_file', **RENAME)))
    assert physical(project) == initial
    observed = []

    def watching(fn):
        def effect(rel, *args):
            rows = ports['journal'].read(plan['plan_id'])
            assert rows[-1]['state'] == 'EFFECT_INTENT' and rows[-1]['target'] == 'res://' + rel
            assert sum(r['state'] == 'RECEIPT' for r in rows) == len(observed)
            assert any(r['state'] == 'USER_CONFIRMED' for r in rows)
            observed.append(rel)
            return fn(rel, *args)
        return effect

    writer = ports['writer']
    with monkeypatch.context() as patch:
        for method in ('move', 'write_raw'):
            patch.setattr(writer, method, watching(getattr(writer, method)))
        receipt = ok(agent, 'assistant_confirm', dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
    assert 'Caller.cs' in observed and 'hero.gd' in observed and 'hero.gd.uid' in observed
    assert (project / 'Caller.cs').read_bytes() == CALLER.replace(b'hero.gd', b'champion.gd')
    assert (ignored / 'Other.cs').read_bytes() == b'\xff'
    ok(agent, 'assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id']))
    assert physical(project) == initial


@pytest.mark.parametrize('directory', [False, True])
def test_panel_refuses_transferring_csharp_before_read_or_journal(http_client, monkeypatch, directory):
    from python.substrate.fs.godot_io import GodotFiles

    http, _, project, state, headers = http_client
    (project / 'Code').mkdir()
    (project / 'Code' / 'Caller.cs').write_bytes(CALLER)
    before = physical(project)
    suffix = '' if directory else '/Caller.cs'
    request = dict(RENAME, old_path='res://Code' + suffix, new_path='res://Dest' + suffix)
    monkeypatch.setattr(GodotFiles, 'read_raw', lambda *_: pytest.fail('read project bytes'))
    response = http.post('/project/refactor/file/preview', json=request, headers=headers)
    assert response.status_code == 400 and response.json['kind'] == 'invalid_input', response.get_json()
    assert 'C#' in response.json['error']
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))


@pytest.mark.parametrize('failure', ['budget', 'parser', 'read'])
def test_incomplete_scan_never_prepares_a_partial_plan(client, failure, monkeypatch):
    from pathlib import Path
    from python.formats.csharp import ParserUnavailable, resource_paths
    from python.kernel.limits import READ_TEXT_MAX_BYTES

    agent, project, state = client
    (project / 'Caller.cs').write_bytes(CALLER)
    (project / 'Other.cs').write_bytes(CALLER.ljust(READ_TEXT_MAX_BYTES + 1) if failure == 'budget' else CALLER)
    before = physical(project)
    if failure == 'parser':
        def unavailable(_):
            raise ParserUnavailable
        monkeypatch.setattr(resource_paths, 'parse_bytes', unavailable)
    elif failure == 'read':
        original = Path.open
        def fail_read(path, mode='r', *args, **kwargs):
            if path.name == 'Other.cs' and mode == 'rb' and project not in path.parents:
                raise OSError('private absolute path')
            return original(path, mode, *args, **kwargs)
        monkeypatch.setattr(Path, 'open', fail_read)
    response = agent.call('assistant_plan', dict(action=dict(RENAME, action='rename_file')))
    assert response['kind'] == ('invalid_input' if failure == 'budget' else 'unavailable'), response
    assert 'C#' in response['message'] and 'private absolute path' not in response['message']
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))


@pytest.mark.parametrize('name', ['A.cs', 'Z.cs'])
def test_other_source_can_shadow_loader_in_either_scan_order(client, name):
    agent, project, state = client
    (project / 'Caller.cs').write_bytes(CALLER)
    other = project / name
    other.write_bytes(b'static class GD { public static void Load<T>(string path) {} }')
    before = physical(project)
    request = dict(action=dict(RENAME, action='rename_file'))
    refusal = agent.call('assistant_plan', request)
    assert refusal.get('kind') == 'invalid_input' and 'GD' in refusal['message'], refusal
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))
    other.unlink()
    assert ok(agent, 'assistant_plan', request)['state'] == 'PREPARED'


@pytest.mark.parametrize('change', ['shadow', 'add', 'remove', 'first'])
def test_rename_rechecks_csharp_sources_before_any_effect(client, change):
    agent, project, state = client
    other = project / 'Other.cs'
    if change != 'first':
        (project / 'Caller.cs').write_bytes(CALLER)
        other.write_bytes(b'class Other {}')
    request = dict(action=dict(RENAME, action='rename_file'))
    plan = ok(agent, 'assistant_plan', request)
    if change == 'remove':
        other.unlink()
    elif change == 'shadow':
        other.write_bytes(b'static class GD { public static void Load<T>(string path) {} }')
    else:
        (project / 'New.CS').write_bytes(CALLER)
    before = physical(project)
    args = dict(plan_id=plan['plan_id'], digest=plan['digest'])
    refused = agent.call('assistant_confirm', dict(args, approved=True))
    assert refused.get('kind') == 'stale_plan', refused
    assert physical(project) == before
    journal = next(state.rglob(plan['plan_id'] + '.jsonl'))
    assert not any(json.loads(row)['state'] in ('APPLYING', 'EFFECT_INTENT', 'COMMITTED')
                   for row in journal.read_text('utf-8').splitlines())
    assert agent.call('write_apply', args).get('kind') in ('denied', 'stale_plan')
    assert physical(project) == before


def test_unchanged_sources_are_not_write_steps_or_diffs(client):
    agent, project, _ = client
    for index in range(105):
        (project / ('Other%d.cs' % index)).write_bytes(b'// unrelated\n')
    (project / 'Caller.cs').write_bytes(CALLER)
    request = dict(action=dict(RENAME, action='rename_file'))
    initial = physical(project)
    first = ok(agent, 'assistant_plan', request)
    (project / 'Other0.cs').write_bytes(b'// updated\n')
    second = ok(agent, 'assistant_plan', request)
    assert first['diffs'] == second['diffs'] and first['digest'] != second['digest']
    assert all('Other' not in diff['path'] for diff in second['diffs'])
    receipt = ok(agent, 'assistant_confirm', dict(plan_id=second['plan_id'], digest=second['digest'], approved=True))
    ok(agent, 'assistant_rollback', dict(plan_id=second['plan_id'], entry_id=receipt['entry_id']))
    assert physical(project) == dict(initial, **{'Other0.cs': b'// updated\n'})


def test_judge_and_planner_agree_about_csharp_loader(client):
    agent, project, state = client
    caller = project / 'Caller.cs'
    action = dict(action='rename_file', path='res://hero.gd', dest='res://champion.gd')
    frame = '```agent_action\n' + json.dumps(action) + '\n```\n===DONE==='
    for valid, source in [(True, CALLER), (False, CALLER.replace(b'"res://hero.gd"', b'path'))]:
        caller.write_bytes(source)
        initial = physical(project)
        judged = ok(agent, 'judge', dict(full_text=frame))
        assert judged['acceptable'] is valid, judged
        if not valid:
            assert 'Caller.cs' in str(judged['blocking'])
        assert physical(project) == initial and not list(state.rglob('plan_*.jsonl'))


@pytest.mark.parametrize('old,new', [
    ('Code/Hero.cs', 'New/Hero.cs'),
    ('Code/Hero.cs', 'Code/Champion.cs'),
    ('Code', 'New'),
])
def test_judge_refuses_the_same_csharp_transfers_as_the_planner(client, old, new):
    agent, project, state = client
    (project / 'Code').mkdir()
    (project / 'Code/Hero.cs').write_bytes(b'using Godot; public partial class Hero : Node {}')
    (project / 'Code/Hero.cs.uid').write_bytes(b'uid://bc0srd1urk0p9\n')
    (project / 'Extra.cs').write_bytes(b'public partial class Hero { public static int PartMarker() => 1; }')
    (project / 'Caller.cs').write_bytes(b'class Caller { int Use() => Hero.PartMarker(); }')
    initial = physical(project)
    action = dict(action='rename_file', path='res://' + old, dest='res://' + new)
    frame = '```agent_action\n' + json.dumps(action) + '\n```\n===DONE==='
    judged = ok(agent, 'judge', dict(full_text=frame))
    assert not judged['acceptable'] and 'C#' in str(judged['blocking']), judged
    assert 'MSBuild' in str(judged['blocking'])
    denied = agent.call('assistant_plan', dict(action=action))
    assert denied['kind'] == 'invalid_input' and 'result' not in denied
    assert 'MSBuild' in denied['message'] and 'класс' in denied['message']
    assert 'partial' in denied['hint'] and 'тип' in denied['hint']
    assert physical(project) == initial and not list(state.rglob('plan_*.jsonl'))


def test_rename_snapshot_ignores_external_csharp_directory_link(client, tmp_path):
    from tests.path_links import create_directory_link, remove_directory_link

    agent, project, _ = client
    (project / 'Caller.cs').write_bytes(CALLER)
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'Bad.cs').write_bytes(b'\xff')
    link = project / 'Linked'
    create_directory_link(outside, link)
    try:
        plan = ok(agent, 'assistant_plan', dict(action=dict(RENAME, action='rename_file')))
        paths = {diff['path'] for diff in plan['diffs']}
        assert 'res://Caller.cs' in paths and not any(p.startswith('res://Linked/') for p in paths)
        assert (outside / 'Bad.cs').read_bytes() == b'\xff'
    finally:
        remove_directory_link(link)


def test_failure_writing_last_csharp_reference_restores_previous_changes(client, monkeypatch):
    _, project, state = client
    for name in ('Caller.cs', 'Other.cs'):
        (project / name).write_bytes(CALLER)
    before = physical(project)
    ports = default_ports(project, 'cli', state_dir=state)
    agent = build_agent(project, profile='cli', state_dir=state, ports=ports)
    plan = ok(agent, 'assistant_plan', dict(action=dict(RENAME, action='rename_file')))
    original = ports['writer'].write_raw
    failed = []

    def fail_last(rel, *args):
        if rel == 'Other.cs' and not failed:
            failed.append(physical(project))
            raise OSError('injected write failure')
        return original(rel, *args)

    monkeypatch.setattr(ports['writer'], 'write_raw', fail_last)
    response = agent.call('assistant_confirm', dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
    assert not response['ok'] and len(failed) == 1
    assert b'champion.gd' in failed[0]['Caller.cs'] and 'champion.gd.uid' in failed[0]
    assert physical(project) == before


def test_explicit_move_without_reference_updates_does_not_change_csharp(client):
    agent, project, _ = client
    (project / 'Caller.cs').write_bytes(CALLER)
    (project / 'Broken.cs').write_bytes(b'\xff')
    before = physical(project)
    action = dict(RENAME, action='rename_file', update_references=False)
    plan = ok(agent, 'assistant_plan', dict(action=action))
    assert all(row['path'] != 'res://Caller.cs' for row in plan['diffs'])
    assert physical(project) == before
    receipt = ok(agent, 'assistant_confirm', dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
    assert (project / 'Caller.cs').read_bytes() == CALLER
    assert (project / 'champion.gd.uid').read_bytes() == before['hero.gd.uid']
    ok(agent, 'assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id']))
    assert physical(project) == before
