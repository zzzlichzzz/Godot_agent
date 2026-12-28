"""ADR-0155: bounded membership, move + edit, consent and inverse effects."""
import json

import pytest

from python.kernel.csharp_transfer import BUILD_BARRIERS
from python.runtime.bootstrap import build_agent, default_ports
from tests.path_links import create_directory_link, remove_directory_link
from tests.py.panel_tf.conftest import http_client, isolated_chat_native_generation, extra_aliases
from tests.py.transfer_t1.test_write import client, physical, ok


PROJECT = (b'<Project Sdk="Godot.NET.Sdk/4.8.0"><PropertyGroup><TargetFramework>net10.0</TargetFramework>'
           b'<EnableDynamicLoading>true</EnableDynamicLoading></PropertyGroup></Project>')
TRANSFER = dict(action='rename_file', old_path='res://Scripts', new_path='res://Moved')
FILE = dict(action='rename_file', old_path='res://Scripts/Hero.cs', new_path='res://Moved/Hero.cs')
RENAME = dict(FILE, new_path='res://Scripts/Champion.cs')
SCRIPT = ('using Godot;\r\npublic partial class Hero : Node {\r\n'
          '    public Hero() {} // Hero\r\n'
          '    public Script Ref() => GD.Load<Script>("res://Scripts/Hero.cs");\r\n'
          '}\r\n').encode('utf-8-sig')


def populate(project):
    for name in BUILD_BARRIERS:
        (project / name).write_bytes(b'<Project />\n')
    (project / 'Game.csproj').write_bytes(PROJECT)
    (project / 'Scripts').mkdir()
    (project / 'Scripts/Hero.cs').write_bytes(SCRIPT)
    (project / 'Scripts/Hero.cs.uid').write_bytes(b'uid://bc0srd1urk0p9\n')
    (project / 'Scripts/Extra.cs').write_bytes(b'public partial class Hero { public static int Id => 1; }')
    (project / 'Caller.cs').write_bytes(b'using Godot; class Caller { Script F() => '
                                        b'ResourceLoader.Load<Script>(@"Scripts/Hero.cs"); }\r\n')
    (project / 'caller.gd').write_bytes(b'extends Node\nconst H = preload("res://Scripts/Hero.cs")\n')
    (project / 'Main.tscn').write_bytes(b'[gd_scene format=3]\n'
                                       b'[ext_resource type="Script" path="res://Scripts/Hero.cs" id="1"]\n')


def decision(plan, approve=True):
    return dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=approve)


def judged(agent, action):
    frame = '```agent_action\n' + json.dumps(action) + '\n```\n===DONE==='
    return ok(agent, 'judge', dict(full_text=frame))


@pytest.mark.parametrize('action', [TRANSFER, FILE], ids=['folder', 'script'])
def test_consent_and_rollback_of_closed_project(client, action, monkeypatch):
    agent, project, state = client
    populate(project)
    if action == TRANSFER:
        (project / 'Scripts/Actors').mkdir()
        (project / 'Scripts/Actors/level.tscn').write_bytes((project / 'Main.tscn').read_bytes())
        (project / 'Scripts/Actors/load.gd').write_bytes((project / 'caller.gd').read_bytes())
        (project / 'Scripts/Actors/load.gd.uid').write_bytes(b'uid://bc0srd1urk0p7\n')
    monkeypatch.setattr('python.substrate.engine.csharp_rename.rename_type',
                        lambda *_: pytest.fail('no change of type name'))
    before = physical(project)
    assert judged(agent, action)['acceptable']
    assert not list(state.rglob('plan_*.jsonl'))
    rejected = ok(agent, 'assistant_plan', dict(action=action))
    assert ok(agent, 'assistant_confirm', decision(rejected, False))['state'] == 'REJECTED'
    assert physical(project) == before
    plan = ok(agent, 'assistant_plan', dict(action=action))
    assert physical(project) == before
    expected = {}
    for path, raw in before.items():
        if action == TRANSFER or path != 'Scripts/Extra.cs':
            path = path.replace('Scripts/', 'Moved/')
        expected[path] = raw.replace(b'Scripts/', b'Moved/')
    diffs = {row['path'][6:]: row['after'] for row in plan['diffs']}
    assert len(diffs) == len(plan['diffs'])
    assert diffs == {p: expected[p].decode() if p in expected else None
                     for p in before.keys() | expected.keys() if before.get(p) != expected.get(p)}
    applied = ok(agent, 'assistant_confirm', decision(plan))
    assert physical(project) == expected
    undo = dict(plan_id=plan['plan_id'], entry_id=applied['entry_id'])
    for name in ['Directory.Build.props', 'Moved/Hero.cs', 'Caller.cs']:
        (project / name).write_bytes(expected[name] + b'\n')
        changed = physical(project)
        assert agent.call('assistant_rollback', undo)['kind'] == 'conflict'
        assert physical(project) == changed
        (project / name).write_bytes(expected[name])
    assert ok(agent, 'assistant_rollback', undo)['state'] == 'ROLLED_BACK'
    assert physical(project) == before and not (project / 'Moved').exists()


@pytest.mark.parametrize('name,raw', [
    ('Game.csproj', PROJECT.replace(b'</Project>', b'<ItemGroup><Compile Include="Scripts/*.cs"/></ItemGroup></Project>')),
    ('Game.csproj', PROJECT.replace(b'</Project>', b'<ItemGroup><Compile Remove="Moved/**/*.cs"/></ItemGroup></Project>')),
    ('Game.csproj', PROJECT.replace(b'</Project>', b'<Import Project="rules.xml"/></Project>')),
    ('Game.csproj', PROJECT.replace(b'<PropertyGroup>', b'<PropertyGroup Condition="true">')),
    ('Game.csproj', PROJECT.replace(b'net10.0', b'net9.0')),
    ('Game.csproj', b'<!DOCTYPE Project><Project />'), ('Game.csproj.user', b'<Project/>'),
    ('Directory.Build.targets', b'<Project><Target Name="Probe" /></Project>'),
    ('Directory.Build.props', None), ('Directory.Packages.props', None), ('extra.csproj', PROJECT),
    ('Scripts/Second.csproj', PROJECT), ('Scripts/Other.CS', b'class Other {}'),
    ('Scripts/.import/Hidden.cs', b'class Hidden {}'), ('obj/Other.cs', b'class Other {}'),
    ('Scripts/Old.cs.uid', b'uid://lost\n'), ('Scripts/.gdignore', b''), ('Scripts/project.godot', b''),
    ('Hidden.scn', b'RSRC'), ('Hidden.res', b'RSRC'),
    ('addons/excluded/Other.cs', b'class Other {}'), ('node_modules/Test.cs', b'class Test {}'),
    ('bad.gd', b'\xff'), ('extra.targets', b'<Project/>'), ('global.json', b'{}'),
    ('Scripts/Extra.cs', b'class Extra {'), ('Scripts/Extra.cs', b'\xff'),
    ('Caller.cs', b'using Godot; class C { object F(string p) => GD.Load<Script>(p); }'),
])
def test_unknown_build_or_partial_scan_fails_without_wal(client, name, raw):
    agent, project, state = client
    populate(project)
    file = project / name
    if raw is None:
        file.unlink()
    else:
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes(raw)
    before = physical(project)
    refused = agent.call('assistant_plan', dict(action=TRANSFER))
    assert refused.get('kind') == 'invalid_input' and 'C#' in refused['message'], refused
    assert not judged(agent, TRANSFER)['acceptable']
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))


def test_link_is_not_an_observable_build_input(client, tmp_path):
    agent, project, state = client
    populate(project)
    outside = tmp_path / 'external'
    outside.mkdir()
    (outside / 'Other.cs').write_bytes(b'\xff')
    link = project / 'Linked'
    create_directory_link(outside, link)
    try:
        refused = agent.call('assistant_plan', dict(action=TRANSFER))
        assert refused.get('kind') == 'invalid_input' and 'MSBuild' in refused['message'], refused
        assert not list(state.rglob('plan_*.jsonl')) and (outside / 'Other.cs').read_bytes() == b'\xff'
    finally:
        remove_directory_link(link)


@pytest.mark.parametrize('folder', ['.import', 'addons', 'node_modules'])
def test_only_csharp_member_in_skipped_subtree_cannot_be_left_behind(client, folder):
    agent, project, state = client
    populate(project)
    nested = project / 'Scripts' / folder
    nested.mkdir()
    for name in ['Hero.cs', 'Hero.cs.uid', 'Extra.cs']:
        (project / 'Scripts' / name).rename(nested / name)
    (project / 'Scripts/Only.gd').write_bytes(b'extends Node\n')
    before = physical(project)
    refused = agent.call('assistant_plan', dict(action=TRANSFER))
    assert refused.get('kind') == 'invalid_input' and 'C#' in refused['message'], refused
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))


def test_closed_project_with_explicitly_excluded_addons(client):
    agent, project, _ = client
    populate(project)
    (project / 'Game.csproj').write_bytes(PROJECT.replace(
        b'</Project>', b'<ItemGroup><Compile Remove="addons/**/*.cs"/></ItemGroup></Project>'))
    (project / 'addons').mkdir()
    (project / 'addons/Excluded.cs').write_bytes(b'not compiled')
    before = physical(project)
    plan = ok(agent, 'assistant_plan', dict(action=TRANSFER))
    assert all('addons' not in r['path'] for r in plan['diffs'])
    receipt = ok(agent, 'assistant_confirm', decision(plan))
    ok(agent, 'assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id']))
    assert physical(project) == before


@pytest.mark.parametrize('existing', ['moved', 'Moved/nested'])
@pytest.mark.parametrize('populated', [True, False])
def test_destination_uses_exact_existing_directory_spelling(client, existing, populated):
    agent, project, state = client
    populate(project)
    parent = project / existing
    parent.mkdir(parents=True)
    if populated:
        (parent / 'Other.gd').write_bytes(b'extends Node\n')
    before = physical(project)
    action = dict(FILE, new_path='res://Moved/Nested/Hero.cs')
    denied = agent.call('assistant_plan', dict(action=action))
    assert denied.get('kind') == 'invalid_input' and 'регистр' in denied['message'], denied
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))
    exact = dict(FILE, new_path=f'res://{existing}/Hero.cs')
    plan = ok(agent, 'assistant_plan', dict(action=exact))
    entry = ok(agent, 'assistant_confirm', decision(plan))['entry_id']
    ok(agent, 'assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=entry))
    assert physical(project) == before and parent.is_dir()


def test_case_change_of_empty_destination_after_preview_is_stale(client):
    agent, project, state = client
    populate(project)
    folder = project / 'Moved'
    folder.mkdir()
    plan = ok(agent, 'assistant_plan', dict(action=FILE))
    folder.rename(project / 'Other')
    (project / 'Other').rename(project / 'moved')
    before = physical(project)
    assert agent.call('assistant_confirm', decision(plan))['kind'] == 'stale_plan'
    assert physical(project) == before
    journal = next(state.rglob(plan['plan_id'] + '.jsonl'))
    assert b'EFFECT_INTENT' not in journal.read_bytes()


@pytest.mark.parametrize('name', ['Hero.cs.UID', 'hero.cs.uid'])
def test_companion_spelling_is_exact_on_all_platforms(client, name):
    agent, project, state = client
    populate(project)
    original = project / 'Scripts/Hero.cs.uid'
    raw = original.read_bytes()
    original.unlink()
    original.with_name(name).write_bytes(raw)
    before = physical(project)
    denied = agent.call('assistant_plan', dict(action=FILE))
    assert denied.get('kind') == 'invalid_input' and '.uid' in denied['message'], denied
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))


@pytest.mark.parametrize('name,change', [
    ('Game.csproj', PROJECT + b'\n'), ('Directory.Build.targets', b'<Project><Import Project="x"/></Project>'),
    ('New.cs', b'public partial class Hero {}'), ('caller.gd', b'extends Node\n'), ('Other.csproj', PROJECT),
    ('Scripts/Extra.cs', b'public partial class Hero {}'), ('Scripts/Hero.cs.uid', b'uid://new\n'),
])
def test_build_and_consumers_are_bound_before_the_first_effect(client, name, change):
    agent, project, state = client
    populate(project)
    plan = ok(agent, 'assistant_plan', dict(action=FILE))
    (project / name).write_bytes(change)
    before = physical(project)
    assert agent.call('assistant_confirm', decision(plan))['kind'] == 'stale_plan'
    assert physical(project) == before and not (project / 'Moved').exists()
    journal = next(state.rglob(plan['plan_id'] + '.jsonl'))
    assert all(json.loads(row)['state'] not in ('APPLYING', 'EFFECT_INTENT', 'COMMITTED')
               for row in journal.read_text('utf-8').splitlines())
    if name == 'Game.csproj':
        refreshed = ok(agent, 'assistant_plan', dict(action=FILE))
        assert refreshed['diffs'] == plan['diffs'] and refreshed['digest'] != plan['digest']


def test_failed_destination_replacement_recovers_uid_and_all_consumers(client, monkeypatch):
    _, project, state = client
    populate(project)
    before = physical(project)
    ports = default_ports(project, 'cli', state_dir=state)
    agent = build_agent(project, profile='cli', state_dir=state, ports=ports)
    plan = ok(agent, 'assistant_plan', dict(action=TRANSFER))
    write = ports['writer'].write_raw
    observed = []

    def inject(rel, raw):
        if rel == 'Moved/Hero.cs' and not observed:
            observed.append(physical(project))
            rows = ports['journal'].read(plan['plan_id'])
            assert rows[-1]['state'] == 'EFFECT_INTENT' and rows[-1]['target'] == 'res://' + rel
            raise OSError('destination edit failed')
        return write(rel, raw)

    monkeypatch.setattr(ports['writer'], 'write_raw', inject)
    assert not agent.call('assistant_confirm', decision(plan))['ok']
    assert observed[0]['Moved/Hero.cs'] == SCRIPT and 'Moved/Hero.cs.uid' in observed[0]
    assert b'Moved/Hero.cs' in observed[0]['Caller.cs']
    assert physical(project) == before and not (project / 'Moved').exists()


def test_http_preview_move_and_edit_have_one_final_destination(http_client):
    http, _, project, _, headers = http_client
    populate(project)
    before = physical(project)
    args = dict(old_path=FILE['old_path'], new_path=FILE['new_path'], update_references=True)
    prefix = '/project/refactor/file/'
    preview = http.post(prefix + 'preview', json=args, headers=headers)
    assert preview.status_code == 200 and physical(project) == before, preview.get_json()
    moved, = [row for row in preview.json['prepared']['diffs'] if row['path'] == FILE['old_path']]
    assert moved['dest'] == FILE['new_path'] and 'Moved/Hero.cs' in str(moved['lines'])
    expected = SCRIPT.replace(b'Scripts/', b'Moved/')
    assert dict(path=FILE['new_path'], before=None, after=expected.decode()) in preview.json['preview']['diffs']
    applied = http.post(prefix + 'apply', json=args, headers=headers)
    assert applied.status_code == 200 and (project / 'Moved/Hero.cs').read_bytes() == expected, applied.get_json()
    undo = dict(entry_id=applied.json['entry_id'])

    def blocked():
        check = http.post('/chat/rollback/preview', json=undo, headers=headers)
        assert check.status_code == 200 and check.json['found'], check.get_json()
        return check.json['blocked']

    assert not blocked()
    for name in ('Directory.Build.props', 'Moved/Hero.cs', 'Scripts/Extra.cs'):
        path = project / name
        raw = path.read_bytes()
        path.write_bytes(raw + b'\n')
        changed = physical(project)
        assert blocked()
        assert http.post('/chat/rollback', json=undo, headers=headers).status_code == 409
        assert physical(project) == changed
        path.write_bytes(raw)
    assert not blocked()
    assert http.post('/chat/rollback', json=undo, headers=headers).status_code == 200
    assert physical(project) == before


def test_rollback_requires_all_move_and_destination_receipts(client):
    from python.kernel.csharp_transfer import rollback_proof, verified_transfer
    from python.kernel.errors import AppError
    from python.kernel.wal_log import plan_of, receipts_of
    agent, project, state = client
    populate(project)
    preview = ok(agent, 'assistant_plan', dict(action=FILE))
    entry = ok(agent, 'assistant_confirm', decision(preview))['entry_id']
    journal = next(state.rglob(preview['plan_id'] + '.jsonl'))
    entries = [json.loads(row) for row in journal.read_text('utf-8').splitlines()]
    plan, receipts = plan_of(entries), receipts_of(entries, entry)
    assert rollback_proof(plan, receipts)['moves'] == {FILE['old_path']: FILE['new_path']}
    move = next(s for s in plan['steps'] if s['target'] == FILE['old_path'])
    assert verified_transfer(plan, move)
    assert not verified_transfer(plan, dict(move, payload=dict(move['payload'], dest='res://Other.cs')))
    assert not verified_transfer(plan, dict(move, payload=dict(move['payload'], already_moved=True)))
    for invalid in [receipts[:-1], receipts + receipts[-1:], receipts[::-1],
                    receipts[:-1] + [dict(receipts[-1], applied_hash='0' * 64)]]:
        with pytest.raises(AppError, match='Квитанции'):
            rollback_proof(plan, invalid)
    saved = journal.read_bytes()
    journal.write_bytes(b''.join(line for line in saved.splitlines(keepends=True)
                                  if json.loads(line).get('receipt', {}).get('step_id') != FILE['new_path']))
    after = physical(project)
    undo = dict(plan_id=preview['plan_id'], entry_id=entry)
    assert agent.call('assistant_rollback', undo)['kind'] == 'conflict'
    assert physical(project) == after
    journal.write_bytes(saved)
    ok(agent, 'assistant_rollback', undo)


def test_panel_history_rejects_missing_wal_even_if_public_result_has_receipts(http_client):
    http, agent, project, state, headers = http_client
    populate(project)
    action = dict(FILE, new_path='res://Hero.cs')
    preview = ok(agent, 'assistant_plan', dict(action=action))
    entry = ok(agent, 'assistant_confirm', decision(preview))['entry_id']
    after = physical(project)
    journal = next(state.rglob(preview['plan_id'] + '.jsonl'))
    saved = journal.read_bytes()
    assert json.loads(saved.splitlines()[-1])['result']['receipts']
    journal.write_bytes(b''.join(line for line in saved.splitlines(keepends=True)
                                  if json.loads(line)['state'] != 'RECEIPT'))
    undo = dict(entry_id=entry)
    check = http.post('/chat/rollback/preview', json=undo, headers=headers)
    assert check.json['found'] and check.json['blocked'], check.get_json()
    assert http.post('/chat/rollback', json=undo, headers=headers).status_code == 409
    assert physical(project) == after
    journal.write_bytes(saved)
    assert http.post('/chat/rollback', json=undo, headers=headers).status_code == 200


def test_only_reference_aware_rename_is_authorized(client):
    agent, project, state = client
    populate(project)
    before = physical(project)
    for action in (dict(TRANSFER, update_references=False), dict(FILE, update_references=False),
                   dict(FILE, new_path='res://Other.gd'), dict(FILE, new_path='res://obj/Hero.cs'),
                   dict(action='move_file', path=FILE['old_path'], dest=FILE['new_path']),
                   dict(action='rename_symbol', kind='class_name', declaration=FILE['old_path']+':2',
                        old_name='Hero', new_name='Champion')):
        response = agent.call('assistant_plan', dict(action=action))
        assert response.get('kind') == 'invalid_input', (action, response)
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))
