"""Compare editing.paths_preview to the committed changes on a disposable project."""
import pytest

from .test_mcp_feedback import call, mcp, ok
from .test_scene_plan_plugins import physical


pytestmark = pytest.mark.needs_live


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed'])
@pytest.mark.parametrize('directory', [True, False], ids=['folder', 'file'])
def test_path_links_match_real_rename_and_distinguish_incomplete_reads(mcp, directory):
    client, project = mcp
    client.rpc('initialize', protocolVersion='2025-11-25')
    (project / 'Scripts').mkdir()
    (project / 'Scripts/A.gd').write_bytes(b'extends Node\n')
    (project / 'Scripts/A.gd.uid').write_bytes(b'uid://bc0srd1urk0p7\n')
    (project / 'Link.gd').write_bytes(b'extends Node\nconst A = preload("./Scripts/A.gd")\n'
                                     b'const B = preload("uid://bc0srd1urk0p7")\n# load(path)\n')
    (project / 'Link.cs').write_bytes(b'\xef\xbb\xbfusing Godot; class Link { void Use(){\r\n'
                                     b'GD.Load<Script>("res://Scripts/A.gd"); // GD.Load(path)\r\n'
                                     b'ResourceLoader.Exists(@"Scripts/A.gd"); }}\r\n')
    (project / 'Uid.cs').write_bytes(b'using Godot; class Uid { void Use(){ GD.Load("uid://bc0srd1urk0p7"); }}')
    (project / 'Node.tscn').write_bytes(b'[gd_scene format=3]\n[ext_resource type="Script" uid="uid://bc0srd1urk0p7" '
                                        b'path="res://Scripts/A.gd" id="1"]\n[node name="Root" type="Node"]\n')
    (project / 'Res.tres').write_bytes(b'[gd_resource type="Resource" format=3]\n'
                                       b'[ext_resource type="Script" path="res://Scripts/A.gd" id="1"]\n[resource]\n')
    old, new = ('Scripts', 'Actors') if directory else ('Scripts/A.gd', 'Scripts/B.gd')
    paths = dict(old_path='res://' + old, new_path='res://' + new)
    action = dict(action='rename_file', **paths)
    before = physical(project)
    legacy = ok(client, 'paths_preview', **paths)
    assert 'links' not in legacy and legacy == ok(client, 'paths_preview', **paths, include_links=False)
    preview = ok(client, 'paths_preview', **paths, include_links=True)
    assert preview == ok(client, 'paths_preview', **paths, include_links=True)
    links = preview['links']
    assert not links['dynamic'] and not links['unavailable']
    assert {(r['path'], r['line'], r['uid']) for r in links['uid_references']} == {
        ('res://' + file, line, 'uid://bc0srd1urk0p7') for file, line in [('Link.gd', 3), ('Uid.cs', 1), ('Node.tscn', 2)]}
    counts = {r['path'][6:]: r['occurrences'] for r in preview['files']}
    assert counts == {'Link.gd': 1, 'Link.cs': 2, 'Node.tscn': 1, 'Res.tres': 1, 'Scripts/A.gd.uid': 0,
                      **({'Scripts/A.gd': 0} if directory else {})}
    assert preview['reference_count'] == 5 and preview['file_count'] == 6
    assert physical(project) == before

    def plan():
        proposed = ok(client, 'assistant_plan', action=action)
        assert sorted(row['path'] for row in proposed['diffs']) == links['changed_paths']
        assert physical(project) == before
        return dict(plan_id=proposed['plan_id'], digest=proposed['digest'])

    assert ok(client, 'assistant_confirm', approved=False, **plan())['state'] == 'REJECTED'
    assert physical(project) == before
    accepted = plan()
    receipt = ok(client, 'assistant_confirm', approved=True, **accepted)
    assert receipt['state'] == 'COMMITTED'
    after = physical(project)
    expected = before.copy()
    dest = 'Actors/A.gd' if directory else 'Scripts/B.gd'
    for suffix in ('', '.uid'):
        expected[dest + suffix] = expected.pop('Scripts/A.gd' + suffix)
    for path in ('Link.gd', 'Link.cs', 'Node.tscn', 'Res.tres'):
        expected[path] = before[path].replace(b'Scripts/A.gd', dest.encode()).replace(b'"./', b'"res://')
    assert after == expected
    assert links['changed_paths'] == sorted('res://' + p for p in before.keys() | after.keys()
                                            if before.get(p) != after.get(p))
    assert ok(client, 'assistant_rollback', plan_id=accepted['plan_id'], entry_id=receipt['entry_id'])['state'] == 'ROLLED_BACK'
    assert physical(project) == before

    (project / 'dynamic.gd').write_bytes(b'extends Node\nfunc other(path):\n    return load(path)\n')
    (project / 'large.gd').write_bytes(b' ' * (5 * 1024 * 1024 + 1))
    (project / 'Other.cs').write_bytes(b'using Godot; class Other { void Use(string path){ GD.Load<Script>(path); }}')
    limited = physical(project)
    result = ok(client, 'paths_preview', **paths, include_links=True)['links']
    assert result['changed_paths'] == links['changed_paths']
    assert {(r['path'], r['line']) for r in result['dynamic']} == {('res://dynamic.gd', 3), ('res://Other.cs', 1)}
    assert [r['path'] for r in result['unavailable']] == ['res://large.gd']
    assert call(client, 'assistant_plan', action=action)['kind'] == 'invalid_input'
    assert physical(project) == limited
