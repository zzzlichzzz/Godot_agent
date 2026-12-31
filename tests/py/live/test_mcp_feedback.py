"""Reported MCP regressions over real stdio and a disposable Godot project."""
import json
import os
from pathlib import Path

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio, physical


pytestmark = pytest.mark.needs_live
SCENE_OPS = {'add_node', 'set_node_property', 'attach_script', 'connect_signal', 'reparent_node'}


@pytest.fixture
def mcp(tmp_path, monkeypatch, request, feedback_executable):
    if not Path(os.environ.get('GODOT_AGENT_GODOT_BIN', '')).is_file():
        pytest.skip('real Godot required')
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    monkeypatch.delenv('GODOT_AGENT_MCP_EDITOR_STATE', raising=False)
    monkeypatch.setenv('GODOT_AGENT_VERIFY_HEADLESS', '1' if getattr(request, 'param', False) else '0')
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'project.godot').write_bytes(b'config_version=5\n[application]\nconfig/name="MCP feedback"\n')
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log', feedback_executable)
    try:
        yield client, project
    finally:
        client.close()


def call(client, name, **arguments):
    reply = client.rpc('tools/call', name=name, arguments=arguments)
    payload = json.loads(reply['content'][0]['text'])
    assert reply['isError'] == (not payload['ok'])
    return payload


def ok(client, name, **arguments):
    payload = call(client, name, **arguments)
    assert payload['ok'], payload
    return payload['result']


def test_code_mode_read_series_and_project_root(mcp):
    client, project = mcp
    (project / 'main.gd').write_bytes(b'# c18_gameplay_smoke.gd\nfunc demo(): pass\n')
    (project / 'empty.gd').write_bytes(b'extends Node\n')
    before = physical(project)
    path = 'res://main.gd'
    for i in range(8):
        data = ok(client, 'functions', path=path if i else 'res://empty.gd')
        assert data['names'] == (['demo'] if i else []) and 'functions' not in data
    assert ok(client, 'functions', path=path, names=[])['names'] == ['demo']
    body = ok(client, 'functions', path=path, names=['demo', 'absent'])
    assert [r['name'] for r in body['functions']] == ['demo'] and body['missing'] == ['absent']
    rows = ok(client, 'search', query='c18_gameplay_smoke.gd', include_rel_prefixes=['.'],
              context_lines=0, max_results=100)['matches']
    assert [row['path'] for row in rows] == [path]
    missing = call(client, 'read', path='res://missing.gd', start_line=1, end_line=55)
    assert missing['kind'] == 'not_found' and not missing['details']['retryable'] and 'result' not in missing
    assert ok(client, 'read', path=rows[0]['path'], start_line=2, end_line=55)['content'] == 'func demo(): pass\n'
    guide = client.rpc('initialize')['instructions']
    tools = {t['name']: t['description'] for t in client.rpc('tools/list')['tools']}
    for tool, key in [('functions', 'result.names'), ('functions', 'result.functions'), ('read', 'result.content')]:
        assert key in guide and key in tools[tool]
    assert physical(project) == before


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
@pytest.mark.parametrize('version', ['2025-06-18', '2025-11-25'])
@pytest.mark.parametrize('extension', [['.gd'], ['gd']], ids=['dotted', 'bare'])
def test_player_navigation_outputs_and_freshness(mcp, version, extension):
    client, project = mcp
    player = project / 'scripts/player'
    (player / 'movement').mkdir(parents=True)
    main = player / 'player.gd'
    source = '# move_and_slide()\nfunc tick():\n\tmove_and_slide()\n\tmove_and_slide()\n'
    main.write_bytes(source.replace('\n', '\r\n').encode('utf-8-sig'))
    (player / 'movement/run.gd').write_bytes(b'func run():\n    move_and_slide()\n')
    (player / 'move.cs').write_bytes(b'// move_and_slide()')
    (project / 'scripts/other.gd').write_bytes(b'# move_and_slide()')
    before = physical(project)
    opts = dict(max_depth=3, only_exts=extension)
    expected = ok(client, 'tree', subdir='res://scripts/player', **opts)
    assert expected['count'] == 2 and not expected['truncated']
    for subdir in ('scripts/player/', 'scripts/player', 'res//scripts/player/', 'res://scripts/player/'):
        assert ok(client, 'tree', subdir=subdir, **opts) == expected
    assert call(client, 'tree', subdir='../other')['kind'] == 'denied'
    assert call(client, 'tree', subdir='scripts/absent')['kind'] == 'not_found'
    args = dict(query='move_and_slide()', only_exts=extension, context_lines=0, include_rel_prefixes=['scripts/player/'])
    original = ok(client, 'search', **args)
    assert len(original['matches']) == 4
    init = client.rpc('initialize', protocolVersion=version, capabilities={}, clientInfo={'name':'probe','version':'1'})
    assert init['protocolVersion'] == version
    reply = client.rpc('tools/call', name='search', arguments=args)
    text = reply['content'][0]['text']
    assert text.count('res://') == 2 and text.count('move_and_slide()') == 4 and 'tick' in text and 'run' in text
    assert reply == {'isError': False, 'content': [{'type': 'text', 'text': text}]}
    assert reply == client.rpc('tools/call', name='search', arguments=dict(args, format='compact'))
    detailed = ok(client, 'search', **args, format='full', include_function=True)
    assert [r.get('function') for r in detailed['matches']].count('tick') == 2
    assert original == ok(client, 'search', **args, format='full')
    report = ok(client, 'search', **args, format='full', metrics=True)['metrics']
    assert (report['matches'], report['files_scanned'], report['files_matched']) == (4, 2, 2)
    code = dict(path='scripts/player/player.gd', names=['tick'])
    named = client.rpc('tools/call', name='functions', arguments=code)
    assert named == {'isError': False, 'content': [{'type': 'text', 'text': source.rstrip()}]}
    assert named == client.rpc('tools/call', name='functions', arguments=dict(code, format='code'))
    assert ok(client, 'functions', **code, format='full')['functions'][0]['snippet'] == source.rstrip()
    assert ok(client, 'functions', path=code['path'])['names'] == ['tick']
    assert ok(client, 'functions', path=code['path'], names=['tick', 'missing'])['missing'] == ['missing']
    assert physical(project) == before
    main.write_bytes(b'func tick(): pass\n')
    after = physical(project)
    page = client.rpc('tools/call', name='search', arguments=dict(args, offset=0))
    assert page == client.rpc('tools/call', name='search', arguments=dict(args, format='compact', offset=0))
    assert 'player.gd' not in page['content'][0]['text'] and 'next_offset=null' in page['content'][0]['text']
    assert len(ok(client, 'search', **args, format='full')['matches']) == 1 and physical(project) == after


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_extension_filters_on_mixed_project(mcp):
    client, project = mcp
    for name in ('README', 'Actor.CS', 'walk.gd', 'levels/main.tscn', 'levels/other.cs',
                 'addons/other/hidden.cs', '.godot/cache.cs', 'Actor.CS.uid'):
        file = project / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b'needle\n')
    before = physical(project)
    client.rpc('initialize', protocolVersion='2025-11-25')
    query = dict(query='needle', format='full', context_lines=0)
    for extensions in ([], [''], [' '], ['unknown']):
        assert ok(client, 'tree', only_exts=extensions)['count'] == 0
        assert not ok(client, 'search', only_exts=extensions, **query)['matches']
    for tool, kwargs in (('tree', {}), ('search', query)):
        assert call(client, tool, only_exts=['cs', None], **kwargs)['kind'] == 'invalid_input'

    dotted = ['.cs', '.tscn']
    mixed = ['', 'CS', '.cs', 'tscn']
    tree = ok(client, 'tree', only_exts=dotted, max_entries=2)
    assert tree['count'] == 2 and tree['truncated']
    assert ok(client, 'tree', only_exts=mixed, max_entries=2) == tree
    assert ok(client, 'tree', only_exts=mixed)['count'] == 3
    paths = []
    for offset in (0, 2):
        page = dict(query, offset=offset, max_results=2)
        full = ok(client, 'search', only_exts=dotted, **page)
        assert ok(client, 'search', only_exts=mixed, **page) == full
        assert full['next_offset'] == (2 if offset == 0 else None)
        paths.extend(row['path'] for row in full['matches'])
    assert paths == ['res://Actor.CS', 'res://levels/main.tscn', 'res://levels/other.cs']
    assert physical(project) == before


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_csharp_method_navigation_and_freshness(mcp):
    client, project = mcp
    path = 'res://Motor.cs'
    body = '''using Godot;
public partial class Motor : CharacterBody3D
{
    public bool TryGrabLedge(bool isJumping, RayCast3D ledge)
    {
        if (!isJumping || !ledge.IsColliding()) return false;
        Velocity = Vector3.Zero;
        return true;
    }

    public int Combine(int x, int y) => x + y;
    public string Combine(
        string x, string y)
    {
        string example = "} // public void Phantom() {}";
        return x + y;
    }
}
'''
    script = project / 'Motor.cs'
    script.write_bytes(body.replace('\n', '\r\n').encode('utf-8-sig'))
    before = physical(project)
    client.rpc('initialize', protocolVersion='2025-11-25')
    assert ok(client, 'functions', path=path)['names'] == ['TryGrabLedge', 'Combine', 'Combine']
    rows = ok(client, 'functions', path=path, names=['Combine', 'TryGrabLedge', 'Phantom'])
    assert rows['missing'] == ['Phantom']
    assert [(f['start_line'], f['end_line']) for f in rows['functions']] == [(11, 11), (12, 17), (4, 9)]
    for row in rows['functions']:
        assert row['snippet'] == '\n'.join(body.splitlines()[row['start_line']-1:row['end_line']])
    code = client.rpc('tools/call', name='functions', arguments=dict(path=path, names=['Combine']))
    assert code['content'][0]['text'] == '\n\n'.join(r['snippet'] for r in rows['functions'][:2])
    args = dict(query='IsColliding', format='full', include_function=True)
    hit, = ok(client, 'search', **args)['matches']
    assert (hit['line'], hit['function']) == (6, 'TryGrabLedge') and len(hit['snippet'].splitlines()) == 5
    assert call(client, 'functions', path='res://addons/other/Motor.cs')['kind'] == 'denied'
    assert before == physical(project)
    stat = script.stat()
    script.write_bytes(script.read_bytes().replace(b'TryGrabLedge', b'TryHoldLedge'))
    os.utime(script, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    after = physical(project)
    assert ok(client, 'functions', path=path)['names'][0] == 'TryHoldLedge'
    assert ok(client, 'search', **args)['matches'][0]['function'] == 'TryHoldLedge'
    assert after == physical(project)


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
@pytest.mark.parametrize('extension', [['.cs'], ['cs']], ids=['dotted', 'bare'])
def test_search_csharp_declaration_and_gdscript_call(mcp, extension):
    client, project = mcp
    signature = 'public Grid Unsupported(Grid blocks, Vector3[] cut, Vector3[] faces)'
    folder = project / 'destruction'
    folder.mkdir()
    (folder / 'Grid.cs').write_bytes((
        'using Godot;\r\npublic class Grid {\r\n    ' + signature + '\r\n    { return blocks; }\r\n}\r\n'
    ).encode('utf-8-sig'))
    (folder / 'break.gd').write_bytes(
        b'extends Node\nfunc run(grid, blocks, cut, faces):\n    return grid.Unsupported(blocks, cut, faces)\n')
    before = physical(project)
    cs, gd = 'res://destruction/Grid.cs', 'res://destruction/break.gd'
    guide = client.rpc('initialize')['instructions']
    tree = ok(client, 'tree', subdir='res://destruction', only_exts=extension)
    assert [item['path'] for item in tree['children']] == [cs]
    assert ok(client, 'read', path=cs)['content'].splitlines()[2].strip() == signature
    declaration = ok(client, 'search', query=signature, context_lines=0)
    assert declaration == {'matches': [{'path': cs, 'line': 3, 'snippet': '3:     ' + signature}],
                           'truncated': False}
    assert ok(client, 'search', query='Unsupported(', only_exts=extension, context_lines=0) == declaration
    both = ok(client, 'search', query='Unsupported(')
    assert sorted((row['path'], row['line']) for row in both['matches']) == [(cs, 3), (gd, 3)]
    assert not both['truncated']
    args = dict(kind='function', old_name='Unsupported')
    symbol = ok(client, 'usages', **args)
    assert symbol['declaration'] == cs + ':3:17'
    assert [(r['path'],r['line'],r['column'],r['confidence']) for r in symbol['usages']] == [
        (cs,3,17,'proven'), (gd,3,17,'probable')]
    assert ok(client, 'usages', declaration_path=cs, **args) == symbol
    card = ok(client, 'usages', declaration=cs+':3:17', function_context=True, **args)['function_context']
    assert card['body'] == '    ' + signature + '\n    { return blocks; }'
    assert call(client, 'analyze_rename', new_name='Other', declaration=cs+':3', **args)['kind']=='invalid_input'
    caller = ok(client, 'usages', kind='function', old_name='run', declaration_path=gd)
    assert any(row['link'] == 'declaration' and row['path'] == gd and row['line'] == 2
               for row in caller['usages'])
    assert physical(project) == before
    assert 'Godot Agent MCP first' in guide and 'C#' in guide
    assert 'start with search alone' in guide and 'declared in GDScript' in guide
    descriptions = {tool['name']: tool['description'] for tool in client.rpc('tools/list')['tools']}
    assert '.cs' in descriptions['search']
    assert all(term in descriptions['usages'] for term in ('GDScript', 'C#', 'search'))


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_functions_rejects_missing_path_but_reads_eight_requested_functions(mcp):
    client, project = mcp
    (project / 'many.gd').write_text(
        '\n'.join('func %s(): pass' % name for name in 'abcdefgh') + '\n',
        encoding='utf-8')
    missing = call(client, 'functions', names=list('abcdefgh'))
    assert missing['kind'] == 'invalid_input' and "'path'" in missing['message']
    body = ok(client, 'functions', path='res://many.gd', names=list('abcdefgh'))
    assert [item['name'] for item in body['functions']] == list('abcdefgh')


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_scene_plan_schema_and_preview(mcp):
    client, project = mcp
    (project / 'base.tscn').write_bytes(
        b'[gd_scene format=3]\n\n[node name="Base" type="Node2D"]\n\n'
        b'[node name="Group" type="Node2D" parent="."]\n\n'
        b'[node name="First" type="Node2D" parent="."]\n\n'
        b'[node name="Second" type="Node2D" parent="."]\n')
    before = physical(project)
    tools = {tool['name']: tool for tool in client.rpc('tools/list')['tools']}
    schema = tools['assistant_plan']['inputSchema']['properties']['action']
    assert schema['type'] == 'object' and 'oneOf' not in schema
    assert 'edit_scene' in schema['properties']['action']['enum']
    add_node = dict(op='add_node', parent='.', name='Marker', type='Marker2D')
    for kind, path in [('create_scene', 'res://new.tscn'), ('edit_scene', 'res://base.tscn')]:
        action = dict(action=kind, scene=path, operations=[add_node])
        if kind == 'create_scene':
            action['root'] = dict(name='New', type='Node2D')
        plan = ok(client, 'assistant_plan', action=action)
        assert plan['state'] == 'PREPARED' and plan['diffs'][0]['path'] == path
        assert 'name="Marker"' in plan['diffs'][0]['after']
        assert physical(project) == before

        assert kind in schema['properties']['action']['enum'], 'MCP does not describe the payload for ' + kind
        operations = schema['properties']['operations']
        assert operations['maxItems'] == 1920
        assert operations['minItems'] == 0
        variants = operations['items']['oneOf']
        assert sum(s.get('properties', {}).get('op', {}).get('enum') == ['reparent_node']
                   for s in variants) == 1
        ops = {s['properties']['op']['enum'][0]: s for s in variants
               if 'op' in s.get('properties', {})}
        assert SCENE_OPS | {'instantiate_scene'} <= ops.keys()
        assert set(ops['add_node']['required']) == set(add_node)
        assert set(ops['instantiate_scene']['required']) == {'op', 'name', 'parent', 'source_scene'}
        assert any(s.get('properties', {}).get('action', {}).get('enum') == ['patch_file']
                   for s in variants)

    large_edit = ok(client, 'assistant_plan', action=dict(
        action='edit_scene', scene='res://base.tscn', operations=[
            dict(op='add_node', parent='.', name='EditPart%02d' % i, type='Marker2D')
            for i in range(21)]))
    assert large_edit['state'] == 'PREPARED'
    assert 'name="EditPart20"' in large_edit['diffs'][0]['after']
    assert physical(project) == before

    boundary = ok(client, 'assistant_plan', action=dict(
        action='create_scene', scene='res://large.tscn', root=dict(name='Large', type='Node2D'),
        operations=[dict(op='add_node', parent='.', name='Part%02d' % i, type='Marker2D')
                    for i in range(64)]))
    assert boundary['state'] == 'PREPARED'
    assert 'name="Part63"' in boundary['diffs'][0]['after']
    assert physical(project) == before

    receipt = ok(client, 'assistant_confirm', plan_id=boundary['plan_id'],
                 digest=boundary['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED'
    committed = physical(project)
    assert committed['large.tscn'] != before.get('large.tscn')
    assert 'name="Part63"' in committed['large.tscn'].decode('utf-8')
    rollback = ok(client, 'assistant_rollback', plan_id=boundary['plan_id'],
                  entry_id=receipt['entry_id'])
    assert rollback['state'] == 'ROLLED_BACK' and physical(project) == before

    staged = ok(client, 'assistant_plan', action=dict(
        action='create_scene', scene='res://too_many.tscn', root=dict(name='TooMany', type='Node2D'),
        operations=[dict(op='add_node', parent='.', name='Extra%02d' % i, type='Marker2D')
                    for i in range(65)]))
    assert staged['state'] == 'PREPARED'
    assert staged['batch']['index'] == 1 and staged['batch']['total'] == 2
    assert [entry['index'] for entry in staged['batch']['stages']] == [1, 2]
    assert staged['batch']['stages'][0]['step']['action'] == 'create_scene'
    assert len(staged['batch']['stages'][0]['step']['operations']) == 64
    assert staged['batch']['stages'][1]['step']['action'] == 'edit_scene'
    assert len(staged['batch']['stages'][1]['step']['operations']) == 1
    assert physical(project) == before

    maximum = ok(client, 'assistant_plan', action=dict(
        action='create_scene', scene='res://maximum.tscn', root=dict(name='Maximum', type='Node2D'),
        operations=[dict(op='add_node', parent='.', name='Maximum%04d' % i, type='Marker2D')
                    for i in range(1920)]))
    manifest = maximum['batch']['stages']
    assert maximum['batch']['total'] == 30 and len(manifest) == 30
    assert [entry['index'] for entry in manifest] == list(range(1, 31))
    assert all(len(entry['step']['operations']) == 64 for entry in manifest)
    assert manifest[0]['step']['action'] == 'create_scene'
    assert all(entry['step']['action'] == 'edit_scene' for entry in manifest[1:])
    assert physical(project) == before

    reparent = ok(client, 'assistant_plan', action=dict(action='edit_scene', scene='res://base.tscn', operations=[
        dict(op='reparent_node', node='First', new_parent='Group', keep_global_transform=False),
        dict(op='reparent_node', node='Second', new_parent='Group', keep_global_transform=False)]))
    assert reparent['state'] == 'PREPARED', reparent
    assert physical(project) == before
    invalid = dict(action, operations=[{'op': 'unknown_operation'}])
    denied = call(client, 'assistant_plan', action=invalid)
    assert denied['kind'] == 'invalid_input', denied
    assert 'instantiate_scene' in denied['message'] and 'unknown_operation' in denied['message']
    assert SCENE_OPS.issubset(denied['message'].replace(',', ' ').replace('.', ' ').split())
    mixed = call(client, 'assistant_plan', action={'action': 'plan', 'steps': [invalid]})
    assert mixed['kind'] == 'denied', mixed
    assert SCENE_OPS.issubset(mixed['hint'].replace(',', ' ').rstrip('.').split())
    assert physical(project) == before


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_large_scene_stages_require_separate_confirmation_and_rollback_exactly(mcp):
    client, project = mcp
    before = physical(project)
    operations = [dict(op='add_node', parent='.', name='Part%02d' % i, type='Marker2D')
                  for i in range(64)]
    operations.append(dict(op='set_node_property', node='Part00', property='visible',
                           value=dict(type='bool', value=False)))
    first = ok(client, 'assistant_plan', action=dict(
        action='create_scene', scene='res://large.tscn', root=dict(name='Large', type='Node2D'),
        operations=operations))
    assert first['batch']['total'] == 2 and first['batch']['index'] == 1
    assert physical(project) == before

    receipt1 = ok(client, 'assistant_confirm', plan_id=first['plan_id'], digest=first['digest'], approved=True)
    assert receipt1['state'] == 'COMMITTED'
    after_first = physical(project)
    raw_first = after_first['large.tscn'].decode('utf-8')
    assert 'name="Part63"' in raw_first and 'visible = false' not in raw_first

    second = ok(client, 'assistant_turn', text='continue', after={
        'plan_id': receipt1['plan_id'], 'entry_id': receipt1['entry_id']})
    assert second['state'] == 'pending_confirmation', second
    assert second['plan']['batch']['index'] == 2 and second['plan']['batch']['total'] == 2
    assert second['action']['action'] == 'edit_scene'
    assert second['action']['operations'][0]['node'] == 'Part00'
    assert physical(project) == after_first

    receipt2 = ok(client, 'assistant_confirm', plan_id=second['plan']['plan_id'],
                  digest=second['plan']['digest'], approved=True)
    assert receipt2['state'] == 'COMMITTED'
    after_second = physical(project)
    assert 'visible = false' in after_second['large.tscn'].decode('utf-8')
    final = ok(client, 'assistant_turn', text='continue', after={
        'plan_id': receipt2['plan_id'], 'entry_id': receipt2['entry_id']})
    assert final['state'] == 'final'

    rollback2 = ok(client, 'assistant_rollback', plan_id=receipt2['plan_id'], entry_id=receipt2['entry_id'])
    assert rollback2['state'] == 'ROLLED_BACK' and physical(project) == after_first
    rollback1 = ok(client, 'assistant_rollback', plan_id=receipt1['plan_id'], entry_id=receipt1['entry_id'])
    assert rollback1['state'] == 'ROLLED_BACK' and physical(project) == before

    state = project.parent / 'state' / 'cli' / 'journal'
    journals_before = {path.name: path.read_bytes() for path in state.glob('*.jsonl')}
    assert journals_before
    refused = call(client, 'assistant_plan', action=dict(
        action='create_scene', scene='res://too_large.tscn', root=dict(name='TooLarge', type='Node2D'),
        operations=[dict(op='add_node', parent='.', name='Node%04d' % i, type='Marker2D')
                    for i in range(1921)]))
    assert refused['kind'] == 'invalid_input' and '1920' in refused['message'] and refused['hint']
    assert physical(project) == before
    assert {path.name: path.read_bytes() for path in state.glob('*.jsonl')} == journals_before


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_large_scene_rejection_and_conflict_do_not_start_the_tail(mcp):
    client, project = mcp
    (project / 'source.tscn').write_bytes(
        b'[gd_scene format=3]\n\n[node name="Source" type="Node2D"]\n')
    before = physical(project)
    state = project.parent / 'state' / 'cli' / 'journal'
    rejected = ok(client, 'assistant_plan', action=dict(
        action='create_scene', scene='res://rejected.tscn', root=dict(name='Rejected', type='Node2D'),
        operations=[dict(op='add_node', parent='.', name='Declined%02d' % i, type='Marker2D')
                    for i in range(65)]))
    assert rejected['batch']['total'] == 2 and physical(project) == before
    journal_names = {path.name for path in state.glob('*.jsonl')}
    assert len(journal_names) == 1
    declined = ok(client, 'assistant_confirm', plan_id=rejected['plan_id'],
                  digest=rejected['digest'], approved=False)
    assert declined['state'] == 'REJECTED' and physical(project) == before
    assert {path.name for path in state.glob('*.jsonl')} == journal_names

    operations = [dict(op='add_node', parent='.', name='Conflict%02d' % i, type='Marker2D')
                  for i in range(64)]
    operations.append(dict(op='instantiate_scene', parent='.', name='Packed',
                           source_scene='res://source.tscn'))
    first = ok(client, 'assistant_plan', action=dict(
        action='create_scene', scene='res://conflict.tscn', root=dict(name='Conflict', type='Node2D'),
        operations=operations))
    receipt = ok(client, 'assistant_confirm', plan_id=first['plan_id'], digest=first['digest'], approved=True)
    scene = project / 'source.tscn'
    scene.write_bytes(scene.read_bytes() + b'\n; external edit between package stages\n')
    changed = physical(project)
    journal_names = {path.name for path in state.glob('*.jsonl')}
    conflict = call(client, 'assistant_turn', text='continue', after={
        'plan_id': receipt['plan_id'], 'entry_id': receipt['entry_id']})
    assert conflict['kind'] == 'stale_plan', conflict
    assert physical(project) == changed
    assert {path.name for path in state.glob('*.jsonl')} == journal_names


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_create_scene_accepts_valid_operations_and_rejects_incomplete_ones(mcp):
    client, project = mcp
    (project / 'source.tscn').write_bytes(
        b'[gd_scene format=3]\n\n[node name="Source" type="Node3D"]\n\n'
        b'[node name="Inner" type="Marker3D" parent="."]\n')

    valid = [
        (dict(action='create_scene', scene='res://empty.tscn',
              root=dict(name='Empty', type='Node3D'), operations=[]),
         ('res://empty.tscn', 'name="Empty"')),
        (dict(action='create_scene', scene='res://add.tscn',
              root=dict(name='WithMarker', type='Node3D'), operations=[
                  dict(op='add_node', parent='.', name='Marker', type='Marker3D')]),
         ('res://add.tscn', 'name="Marker"')),
        (dict(action='create_scene', scene='res://instance.tscn',
              root=dict(name='WithInstance', type='Node3D'), operations=[
                  dict(op='instantiate_scene', parent='.', name='SourceInstance',
                       source_scene='res://source.tscn')]),
         ('res://instance.tscn', 'path="res://source.tscn"')),
    ]
    for action, (path, expected) in valid:
        before = physical(project)
        plan = ok(client, 'assistant_plan', action=action)
        assert plan['state'] == 'PREPARED' and [row['path'] for row in plan['diffs']] == [path]
        assert expected in plan['diffs'][0]['after'] and physical(project) == before

    root = dict(name='Invalid', type='Node3D')
    invalid = [
        (dict(action='create_scene', scene='res://missing-instance-fields.tscn', root=root,
              operations=[dict(op='instantiate_scene')]), ('name', 'parent', 'source_scene')),
        (dict(action='create_scene', scene='res://missing-add-fields.tscn', root=root,
              operations=[dict(op='add_node')]), ('name', 'parent', 'type')),
        (dict(action='create_scene', scene='res://missing-scene-fields.tscn'), ('operations', 'root')),
        (dict(action='create_scene', scene='res://missing-root-name.tscn', root={}, operations=[]),
         ('root', 'name')),
        (dict(action='create_scene', scene='res://unknown-operation.tscn', root=root,
              operations=[dict(op='bogus')]), ('bogus', 'instantiate_scene')),
    ]
    for action, fragments in invalid:
        before = physical(project)
        rejected = call(client, 'assistant_plan', action=action)
        assert rejected['kind'] == 'invalid_input' and all(fragment in rejected['message'] for fragment in fragments)
        assert physical(project) == before


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_scene_material_resource_path_previews_confirms_and_rolls_back(mcp):
    client, project = mcp
    (project / 'hit_flash_material.tres').write_bytes(
        b'[gd_resource type="ShaderMaterial" format=3]\n\n[resource]\n')
    scene = project / 'player.tscn'
    scene.write_bytes(
        b'[gd_scene format=3]\n\n[node name="Player" type="Node2D"]\n\n'
        b'[node name="Sprite2D" type="Sprite2D" parent="."]\n')
    before = physical(project)
    action = dict(action='edit_scene', scene='res://player.tscn', operations=[dict(
        op='set_node_property', node='Sprite2D', property='material',
        value=dict(type='ResourcePath', value='res://hit_flash_material.tres'))])
    plan = ok(client, 'assistant_plan', action=action)
    after = plan['diffs'][0]['after']
    assert 'type="Material"' in after
    assert 'path="res://hit_flash_material.tres"' in after
    assert 'material = ExtResource(' in after
    assert physical(project) == before
    material = project / 'hit_flash_material.tres'
    original_material = material.read_bytes()
    material.write_bytes(original_material + b'\n')
    conflict = call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert conflict['kind'] == 'stale_plan' and (project / 'player.tscn').read_bytes() == before['player.tscn']
    material.write_bytes(original_material)
    plan = ok(client, 'assistant_plan', action=action)
    after = plan['diffs'][0]['after']
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED'
    assert (project / 'player.tscn').read_bytes() == after.encode('utf-8')
    ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert physical(project) == before

    missing = dict(action)
    missing['operations'] = [dict(action['operations'][0], value=dict(
        type='ResourcePath', value='res://missing_material.tres'))]
    rejected = call(client, 'assistant_plan', action=missing)
    assert rejected['kind'] == 'invalid_input' and 'Ресурс не найден' in rejected['message']
    assert physical(project) == before

    incompatible = project / 'plain_resource.tres'
    incompatible.write_bytes(b'[gd_resource type="Resource" format=3]\n\n[resource]\n')
    incompatible_action = dict(action, operations=[dict(action['operations'][0], value=dict(
        type='ResourcePath', value='res://plain_resource.tres'))])
    rejected = call(client, 'assistant_plan', action=incompatible_action)
    assert rejected['kind'] == 'invalid_input'
    assert physical(project) == before | {'plain_resource.tres': incompatible.read_bytes()}


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_scene_null_clears_many_material_overrides_with_full_write_guards(mcp):
    client, project = mcp
    scene = project / 'player_visual.tscn'
    nodes = [
        ('Player', 'Node3D', '.'),
        ('Rig', 'Node3D', '.'),
        ('Torso', 'MeshInstance3D', 'Rig'),
        ('HeadPivot', 'Node3D', 'Rig'),
        ('Head', 'MeshInstance3D', 'Rig/HeadPivot'),
        ('RightArmPivot', 'Node3D', 'Rig'),
        ('Arm', 'MeshInstance3D', 'Rig/RightArmPivot'),
        ('ElbowPivot', 'Node3D', 'Rig/RightArmPivot'),
        ('Forearm', 'MeshInstance3D', 'Rig/RightArmPivot/ElbowPivot'),
        ('LeftArmPivot', 'Node3D', 'Rig'),
        ('Arm', 'MeshInstance3D', 'Rig/LeftArmPivot'),
        ('ElbowPivot', 'Node3D', 'Rig/LeftArmPivot'),
        ('Forearm', 'MeshInstance3D', 'Rig/LeftArmPivot/ElbowPivot'),
        ('HipsPivot', 'Node3D', 'Rig'),
        ('RightLegPivot', 'Node3D', 'Rig/HipsPivot'),
        ('Leg', 'MeshInstance3D', 'Rig/HipsPivot/RightLegPivot'),
        ('KneePivot', 'Node3D', 'Rig/HipsPivot/RightLegPivot'),
        ('LowerLeg', 'MeshInstance3D', 'Rig/HipsPivot/RightLegPivot/KneePivot'),
        ('LeftLegPivot', 'Node3D', 'Rig/HipsPivot'),
        ('Leg', 'MeshInstance3D', 'Rig/HipsPivot/LeftLegPivot'),
        ('KneePivot', 'Node3D', 'Rig/HipsPivot/LeftLegPivot'),
        ('LowerLeg', 'MeshInstance3D', 'Rig/HipsPivot/LeftLegPivot/KneePivot'),
    ]
    material = b'[sub_resource type="StandardMaterial3D" id="StandardMaterial3D_test"]\n\n'
    scene_lines = [b'[gd_scene format=3]\n\n', material]
    for index, (name, node_type, parent) in enumerate(nodes):
        line = f'[node name="{name}" type="{node_type}"'
        if index and parent == '.':
            line += ' parent="."'
        elif parent != '.':
            line += f' parent="{parent}"'
        line += ']\n'
        scene_lines.append(line.encode('utf-8'))
        if node_type == 'MeshInstance3D':
            scene_lines.append(b'material_override = SubResource("StandardMaterial3D_test")\n')
        scene_lines.append(b'\n')
    scene.write_bytes(b''.join(scene_lines))
    paths = [
        'Rig/Torso', 'Rig/HeadPivot/Head',
        'Rig/RightArmPivot/Arm', 'Rig/RightArmPivot/ElbowPivot/Forearm',
        'Rig/LeftArmPivot/Arm', 'Rig/LeftArmPivot/ElbowPivot/Forearm',
        'Rig/HipsPivot/RightLegPivot/Leg',
        'Rig/HipsPivot/RightLegPivot/KneePivot/LowerLeg',
        'Rig/HipsPivot/LeftLegPivot/Leg',
        'Rig/HipsPivot/LeftLegPivot/KneePivot/LowerLeg',
    ]
    operations = [dict(op='set_node_property', node=path, property='material_override', value=None)
                  for path in paths]
    action = dict(action='edit_scene', scene='res://player_visual.tscn', operations=operations)
    before = physical(project)

    plan = ok(client, 'assistant_plan', action=action)
    after = plan['diffs'][0]['after']
    assert plan['state'] == 'PREPARED' and physical(project) == before
    assert after.count('material_override') == 0

    for invalid in (
        dict(operations=[dict(operations[0], value=dict(type='Material', value=None))]),
        dict(operations=[{key: value for key, value in operations[0].items() if key != 'value'}]),
        dict(operations=[dict(operations[0], property='visible', value=None)]),
    ):
        rejected = call(client, 'assistant_plan', action=dict(action, **invalid))
        assert rejected['kind'] == 'invalid_input' and not rejected['ok'], rejected
        assert physical(project) == before

    scene.write_bytes(before['player_visual.tscn'] + b'\n')
    changed = physical(project)
    conflict = call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert conflict['kind'] == 'stale_plan' and physical(project) == changed

    scene.write_bytes(before['player_visual.tscn'])
    plan = ok(client, 'assistant_plan', action=action)
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED' and scene.read_text(encoding='utf-8') == plan['diffs'][0]['after']
    ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert physical(project) == before

    tagged = dict(action, operations=[dict(operations[0], value=dict(type='Nil', value=None))])
    tagged_plan = ok(client, 'assistant_plan', action=tagged)
    tagged_receipt = ok(client, 'assistant_confirm', plan_id=tagged_plan['plan_id'], digest=tagged_plan['digest'], approved=True)
    ok(client, 'assistant_rollback', plan_id=tagged_plan['plan_id'], entry_id=tagged_receipt['entry_id'])
    assert physical(project) == before


def test_standalone_limits_visible_before_calls(mcp):
    client, project = mcp
    guide = client.rpc('initialize')['instructions']
    tools = {tool['name']: tool for tool in client.rpc('tools/list')['tools']}
    context = ok(client, 'context', sections=['project', 'editor', 'runtime'])
    assert context['sections']['project']['source'] == 'fs'
    assert {'editor': 'no_module', 'runtime': 'no_module'} == {
        row['name']: row['reason'] for row in context['unavailable']}
    (project / 'example.gd').write_bytes(b'extends Node\n')
    verify = ok(client, 'verify', path='res://example.gd', kinds=['headless'])
    assert not verify['checked'] and verify['unavailable'][0]['kind'] == 'headless'
    assert 'no_module' in guide and 'headless' in guide
    assert 'headless' in tools['verify']['description']
    assert 'provider/model' in tools['assistant_turn']['description']
    hidden = project / 'addons' / 'godot_agent' / 'implementation.gd'
    hidden.parent.mkdir(parents=True)
    hidden.write_bytes(b'extends Node\n# search_marker\n')
    (project / 'example.gd').write_bytes(b'extends Node\n# search_marker\n')
    protected = call(client, 'read', path='res://addons/godot_agent/implementation.gd')
    assert protected['kind'] == 'denied' and 'scene_deps' in protected['hint'] and 'search_marker' not in str(protected)
    (project / 'Main.tscn').write_bytes(
        b'[gd_scene load_steps=2 format=3]\n[ext_resource type="Script" path="res://example.gd" id="1"]\n'
        b'[node name="Main" type="Node"]\nscript = ExtResource("1")\n')
    assert 'res://example.gd' in ok(client, 'scene', path='res://Main.tscn')['text']
    assert ok(client, 'scene_deps', path='res://Main.tscn')['added'] == []
    assert 'scene for scripts, instances and resources' in guide and 'scene_deps for unconnected _on_' in guide
    assert 'через scene,' in protected['hint'] and '_on_' in protected['hint']
    hidden_search = ok(client, 'search', query='search_marker', include_rel_prefixes=['addons/godot_agent'])
    assert not hidden_search['matches']
    assert {row['path'] for row in ok(client, 'search', query='search_marker')['matches']} == {'res://example.gd'}


def test_packed_scene_preview_guard_confirm_and_rollback(mcp):
    client, project = mcp
    base = project / 'base.tscn'
    source = project / 'source.tscn'
    base.write_bytes(b'[gd_scene format=3]\n\n[node name="Base" type="Node2D"]\n')
    source.write_bytes(b'[gd_scene format=3]\n\n[node name="Source" type="Node2D"]\n\n'
                       b'[node name="Inner" type="Marker2D" parent="."]\n')
    before = physical(project)
    action = dict(action='edit_scene', scene='res://base.tscn', operations=[
        dict(op='instantiate_scene', parent='.', name='Instance', source_scene='res://source.tscn')])
    plan = ok(client, 'assistant_plan', action=action)
    after = plan['diffs'][0]['after']
    assert 'path="res://source.tscn"' in after and 'type="PackedScene"' in after
    assert 'name="Instance"' in after and 'instance=ExtResource(' in after
    assert 'name="Inner"' not in after and physical(project) == before

    source.write_bytes(source.read_bytes().replace(b'Inner', b'Changed'))
    conflict = call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert conflict['kind'] == 'stale_plan' and base.read_bytes() == before['base.tscn']
    source.write_bytes(before['source.tscn'])
    plan = ok(client, 'assistant_plan', action=action)
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED' and 'instance=ExtResource(' in base.read_text(encoding='utf-8')
    assert source.read_bytes() == before['source.tscn']
    ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert physical(project) == before

    source.write_bytes(b'[gd_scene load_steps=2 format=3]\n\n'
                       b'[ext_resource type="PackedScene" path="res://base.tscn" id="1"]\n\n'
                       b'[node name="Source" instance=ExtResource("1")]\n')
    circular = physical(project)
    error = call(client, 'assistant_plan', action=action)
    assert error['kind'] == 'invalid_input' and 'цикл' in error['message'].lower()
    assert physical(project) == circular


def _scripted_source(project, name, marker):
    script_name = name.lower() + '.gd'
    canary = ('@tool\nextends %s\nstatic var mark = FileAccess.open(%s, FileAccess.WRITE)\n'
              % ('Node3D' if name == 'Player' else 'Resource', json.dumps(marker.as_posix())))
    script = project / script_name
    script.write_bytes(canary.encode('utf-8'))
    uid = b'uid://bc0srd1urk0p7\n' if name == 'Player' else b'uid://bc0srd1urk0p9\n'
    (project / (script_name + '.uid')).write_bytes(uid)
    source = project / (name.lower() + '.tscn')
    script_ref = b'[ext_resource type="Script" path="res://' + script_name.encode('ascii') + b'" id="1"]\n\n'
    if name == 'Player':
        dependency = script
        source.write_bytes(b'[gd_scene format=3]\n\n' + script_ref +
                           b'[node name="Player" type="Node3D"]\nscript = ExtResource("1")\n')
    else:
        dependency = project / 'catalog.tres'
        dependency.write_bytes(b'[gd_resource type="Resource" format=3]\n\n' + script_ref +
                               b'[resource]\nscript = ExtResource("1")\n')
        source.write_bytes(b'[gd_scene format=3 uid="uid://bc0srd1urk0p8"]\n\n'
                           b'[ext_resource type="Resource" path="res://catalog.tres" id="1"]\n\n'
                           b'[node name="Fortress" type="Node3D"]\nmetadata/catalog = ExtResource("1")\n')
    return source, dependency


@pytest.mark.parametrize('name', ['Player', 'Fortress'])
def test_packed_scene_links_to_scripted_dependencies(mcp, name):
    client, project = mcp
    marker = project.parent / 'script-ran-during-preview'
    source, dependency = _scripted_source(project, name, marker)
    before = physical(project)
    scene = 'res://composed.tscn'
    action = dict(action='create_scene', scene=scene, root=dict(name='Composed', type='Node3D'), operations=[
        dict(op='instantiate_scene', parent='.', name=name, source_scene='res://' + source.name)])
    plan = ok(client, 'assistant_plan', action=action)
    after = plan['diffs'][0]['after']
    assert [row['path'] for row in plan['diffs']] == [scene]
    assert f'path="res://{source.name}"' in after and f'name="{name}"' in after
    assert 'type="PackedScene"' in after and 'instance=ExtResource(' in after
    assert ('uid="uid://bc0srd1urk0p8"' in after) == (name == 'Fortress')
    assert name.lower() + '.gd' not in after and 'catalog.tres' not in after
    assert physical(project) == before and not marker.exists()

    original = dependency.read_bytes()
    dependency.write_bytes(original + b'\n')
    args = dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert call(client, 'assistant_confirm', **args)['kind'] == 'stale_plan'
    assert not (project / 'composed.tscn').exists() and not marker.exists()
    dependency.write_bytes(original)
    plan = ok(client, 'assistant_plan', action=action)
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED'
    assert (project / 'composed.tscn').read_bytes() == plan['diffs'][0]['after'].encode('utf-8')
    ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert physical(project) == before and not marker.exists()


def test_packed_scene_guards_nested_shader_include(mcp):
    client, project = mcp
    source, _ = _scripted_source(project, 'Fortress', project.parent / 'script-ran-during-preview')
    source.write_bytes(source.read_bytes().replace(
        b'[node', b'[ext_resource type="Shader" path="res://stone.gdshader" id="2"]\n\n[node'))
    (project / 'stone.gdshader').write_bytes(b'shader_type spatial;\n#include "common.gdshaderinc"\n')
    (project / 'common.gdshaderinc').write_bytes(b'#include "res://layout.gdshaderinc"\n')
    layout = project / 'layout.gdshaderinc'
    layout.write_bytes(b'const float SCALE = 1.0;\n')
    before = physical(project)
    action = dict(action='create_scene', scene='res://composed.tscn', root=dict(name='Root', type='Node3D'), operations=[
        dict(op='instantiate_scene', parent='.', name='Fortress', source_scene='res://fortress.tscn')])
    plan = ok(client, 'assistant_plan', action=action)
    assert 'path="res://fortress.tscn"' in plan['diffs'][0]['after']
    assert physical(project) == before
    layout.write_bytes(b'const float SCALE = 2.0;\n')
    changed = physical(project)
    assert call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'],
                approved=True)['kind'] == 'stale_plan'
    assert physical(project) == changed and not (project.parent / 'script-ran-during-preview').exists()


def test_attach_coordinator_preserves_typed_node_exports(mcp):
    client, project = mcp
    marker = project.parent / 'script-ran-during-preview'
    backend = project / 'backend.gd'
    backend.write_bytes(('extends Node3D\nstatic var mark = FileAccess.open(%s, FileAccess.WRITE)\n'
                         % json.dumps(marker.as_posix())).encode('utf-8'))
    (project / 'coordinator.gd').write_bytes(
        b'extends Node3D\nconst Backend = preload("res://backend.gd")\n'
        b'@export var fortress: Backend\n@export var status_label: Label = null\n'
        b'@export_range(0.1, 4.0, 0.1) var shot_radius := 2.4\n')
    scene = project / 'composed.tscn'
    scene.write_bytes(b'[gd_scene format=3]\n\n[node name="Root" type="Node3D"]\n')
    before = physical(project)
    action = dict(action='edit_scene', scene='res://composed.tscn', operations=[
        dict(op='attach_script', node='.', script='res://coordinator.gd')])
    plan = ok(client, 'assistant_plan', action=action)
    after = plan['diffs'][0]['after']
    assert 'path="res://coordinator.gd"' in after and 'script = ExtResource(' in after
    assert 'backend.gd' not in after and physical(project) == before and not marker.exists()

    backend.write_bytes(before['backend.gd'] + b'\n')
    assert call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'],
                approved=True)['kind'] == 'stale_plan'
    assert scene.read_bytes() == before['composed.tscn'] and not marker.exists()
    backend.write_bytes(before['backend.gd'])

    scene.write_bytes(b'[gd_scene format=3]\n'
                      b'[ext_resource type="Script" path="res://coordinator.gd" id="1"]\n'
                      b'[ext_resource type="Script" path="res://backend.gd" id="2"]\n'
                      b'[node name="Root" type="Node3D" node_paths=PackedStringArray("fortress", "status_label")]\n'
                      b'script = ExtResource("1")\nfortress = NodePath("Fortress")\nstatus_label = NodePath("Label")\n'
                      b'[node name="Fortress" type="Node3D" parent="."]\nscript = ExtResource("2")\n'
                      b'[node name="Label" type="Label" parent="."]\n')
    before = physical(project)
    action['operations'] = [dict(op='add_node', name='Marker', type='Marker3D', parent='.')]
    preview = ok(client, 'assistant_plan', action=action)['diffs'][0]['after']
    assert 'fortress = NodePath("Fortress")' in preview and 'status_label = NodePath("Label")' in preview
    assert 'node_paths=PackedStringArray("fortress", "status_label")' in preview
    assert physical(project) == before and not marker.exists()


def test_combine_scene_links_and_attach_a_coordinator(mcp):
    client, project = mcp
    marker = project.parent / 'script-ran-during-preview'
    _scripted_source(project, 'Player', marker)
    _scripted_source(project, 'Fortress', marker)
    template = b'[gd_scene format=3]\n\n[node name="Root" type="Node3D"]\n'
    for name in ('environment', 'debris', 'composed'):
        (project / (name + '.tscn')).write_bytes(template)
    (project / 'coordinator.gd').write_bytes(b'extends Node3D\n')
    before = physical(project)
    names = ('Environment', 'Fortress', 'Debris', 'Player')
    operations = [dict(op='instantiate_scene', parent='.', name=name, source_scene=f'res://{name.lower()}.tscn')
                  for name in names]
    operations.append(dict(op='attach_script', node='.', script='res://coordinator.gd', replace_existing=True))
    plan = ok(client, 'assistant_plan', action=dict(action='edit_scene', scene='res://composed.tscn', operations=operations))
    assert plan['state'] == 'PREPARED' and len(plan['diffs']) == 1
    after = plan['diffs'][0]['after']
    assert after.count('instance=ExtResource(') == len(names)
    assert all(f'name="{name}"' in after and f'path="res://{name.lower()}.tscn"' in after for name in names)
    assert 'path="res://coordinator.gd"' in after and 'script = ExtResource(' in after
    assert physical(project) == before and not marker.exists()


@pytest.mark.parametrize('mcp', [True], indirect=True)
def test_verify_headless_checks_gd_without_running_it(mcp):
    client, project = mcp
    script = project / 'probe.gd'
    marker = project.parent / 'unexpected-script-execution'
    attempt = 'FileAccess.open(%s, FileAccess.WRITE)' % json.dumps(marker.as_posix())

    def verify(source):
        script.write_text(source, encoding='utf-8')
        before = physical(project)
        result = ok(client, 'verify', path='res://probe.gd', kinds=['headless'])
        assert physical(project) == before and not marker.exists()
        return result

    valid = verify('extends Node\nfunc _init():\n\t%s\n' % attempt)
    assert valid['checked'] and not valid['problems'] and valid['kinds'] == ['headless']
    assert not valid['unavailable']
    invalid = verify('extends Node\nfunc bad() -> void:\n\tvar value: int = "text"\n')
    assert invalid['checked'] and invalid['kinds'] == ['headless'] and invalid['problems']
    for unsafe in ('static var attempt = ' + attempt, 'const DEP = preload("res://probe.gd")'):
        rejected = verify('extends Node\n' + unsafe + '\n')
        assert not rejected['checked'] and not rejected['kinds']
        assert rejected['unavailable'] == [{'kind': 'headless', 'reason': 'unsafe_for_isolated_check'}]


def test_chat_configuration_visible_without_sending(mcp):
    client, project = mcp
    state = project.parent / 'state' / 'cli'
    config = state / 'api_config' / 'api_keys.json'

    def chat_configuration():
        return ok(client, 'context', sections=['chat'])['sections']['chat']

    assert 'chat' not in ok(client, 'context')['sections']
    assert chat_configuration() == {'configuration': 'missing_provider'}
    assert not config.parent.exists()
    config.parent.mkdir(parents=True)

    def write_config(data):
        config.write_text(json.dumps(data), encoding='utf-8')

    write_config({'defaults': {'provider': 'ollama'}})
    assert chat_configuration() == {'configuration': 'missing_model'}
    write_config({'defaults': {'provider': 'ollama'}, 'providers': {
        'ollama': {'model': 'synthetic-model', 'keys': ['not-a-real-key']}}})
    before = physical(state)
    assert chat_configuration() == {'configuration': 'configured'}
    assert physical(state) == before and not (state / 'assistant_chat').exists()
    config.write_text('{', encoding='utf-8')
    assert chat_configuration() == {'configuration': 'unavailable'}


@pytest.mark.parametrize(('path', 'before_text', 'invalid', 'valid', 'kind'), [
    ('settings.json', None, '{"enabled": }\n', '{"enabled": true}\n', 'json'),
    ('fixture.py', 'value = 1\n', 'value =\n', 'raise RuntimeError("must not run")\n', 'py'),
])
def test_text_plan_checks_final_syntax(mcp, path, before_text, invalid, valid, kind):
    client, project = mcp
    uri = 'res://' + path
    if before_text is not None:
        (project / path).write_bytes(before_text.encode('utf-8'))
    before = physical(project)
    broken = ({'create_file': {'path': uri, 'content': invalid}} if before_text is None
              else {'patch_file': {'path': uri, 'search': before_text, 'replace': invalid}})
    rejected = call(client, 'assistant_plan', operations=[broken])
    assert not rejected['ok'] and rejected['kind'] == 'invalid_input', rejected
    assert uri in rejected['message'] and 'syntax:' in rejected['message']
    assert physical(project) == before

    fix = {'patch_file': {'path': uri, 'search': invalid, 'replace': valid}}
    plan = ok(client, 'assistant_plan', operations=[broken, fix])
    assert plan['state'] == 'PREPARED' and plan['diffs'][0]['after'] == valid
    assert physical(project) == before
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED'
    result = ok(client, 'verify', path=uri, kinds=[kind])
    assert result['checked'] and not result['problems']
    ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert physical(project) == before


def test_rollback_blocks_before_deleting_files_when_uid_appeared(mcp):
    client, project = mcp
    before = physical(project)
    plan = ok(client, 'assistant_plan', operations=[
        {'create_file': {'path': 'res://new/nested/example.gd', 'content': 'extends Node\n'}},
        {'create_file': {'path': 'res://note.txt', 'content': 'keep until rollback\n'}},
    ])
    assert physical(project) == before
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED'
    root_uid = project / 'note.txt.uid'
    root_uid.write_bytes(b'uid://root-file-sidecar\n')
    committed = physical(project)
    args = dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    blocked = call(client, 'assistant_rollback', **args)
    assert blocked['kind'] == 'conflict', blocked
    assert blocked['details'] == {'path': 'res://note.txt.uid', 'reason': 'post_state_mismatch'}
    assert physical(project) == committed
    root_uid.unlink()

    uid = project / 'new' / 'nested' / 'example.gd.uid'
    # Simulate the editor's post-apply import without opening the user's editor.
    uid.write_bytes(b'uid://example\n')
    committed = physical(project)
    blocked = call(client, 'assistant_rollback', **args)
    assert blocked['kind'] == 'conflict', blocked
    assert physical(project) == committed
    assert blocked['details'] == {'path': 'res://new/nested', 'reason': 'directory_changed'}

    uid.unlink()
    assert ok(client, 'assistant_rollback', **args)['state'] == 'ROLLED_BACK'
    assert physical(project) == before and not (project / 'new').exists()
