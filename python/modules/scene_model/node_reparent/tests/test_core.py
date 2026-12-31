"""Permanent specification cases captured from prepare, not old test code."""
import ast
import base64
import hashlib
import json
from pathlib import Path

import pytest

from tests.py.node_c7_ports import c7_ports
from ..domain import core

ROOT = Path(__file__).resolve().parents[5]
CORPUS = ROOT / 'fixtures/corpus/scene_model/node_reparent'
MANIFEST = json.loads((CORPUS / 'manifest.json').read_text(encoding='utf-8'))
CASES = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(CORPUS.glob('[0-9]*.json'))]
LOGIC = [r for r in CASES if r['args']['path'] == 'res://main.tscn']


def supplied(record):
    project = ROOT / 'fixtures/projects' / record['fixture']
    return (project / 'main.tscn').read_bytes(), {
        'res://' + p.relative_to(project).as_posix(): p.read_bytes()
        for p in project.rglob('*.gd') if 'addons' not in p.relative_to(project).parts}


def plan(record, ports):
    raw, scripts = supplied(record)
    a = record['args']
    return core.prepare_reparent(raw, a['path'], a['node'], a['new_parent'],
                                 scripts, ports['gd_lint'], ports['node_diff'],
                                 update_scripts=a.get('update_scripts', True))


@pytest.mark.parametrize('record', LOGIC, ids=lambda r: r['id'])
def test_full_native_plan_or_literal_refusal(record, c7_ports):
    expected = record['expect']
    if not expected['ok']:
        with pytest.raises(ValueError) as got:
            plan(record, c7_ports)
        assert str(got.value) == expected['message']
        return
    result = plan(record, c7_ports)
    assert result == expected['result']
    project = ROOT / 'fixtures/projects' / record['fixture']
    assert result['affected_paths'] == [f['path'] for f in result['files']]
    assert result['reference_count'] == sum(f['occurrences'] for f in result['files'])
    for f in result['files']:
        before = base64.b64decode(f['before_bytes'], validate=True)
        after = base64.b64decode(f['after_bytes'], validate=True)
        assert before == (project / f['path'][6:]).read_bytes()
        assert hashlib.sha256(before).hexdigest() == f['before_hash']
        assert before.startswith(b'\xef\xbb\xbf') == after.startswith(b'\xef\xbb\xbf')
        assert len(f['diff']['lines']) <= 600
        for row in f['diff']['lines']:
            assert len(row) == 4 and row[0] in ('@', ' ', '+', '-')
            assert all(v is None or type(v) is int for v in row[1:3])


def test_manifest_source_case_input_and_read_only_pins():
    assert len(CASES) == 32 and MANIFEST['reference_commit'] == 'ba0535d4dec43c32750e601a6ca86e377abc6af3'
    assert MANIFEST['references'][0]['sha256'] == '2d708a384177fa0a8d4636f3f2dd373508ee316216319edf7d793255d8918a29'
    assert MANIFEST['references'][0]['bytes'] == 46881
    assert {p['path'] for p in MANIFEST['cases']} == {p.name for p in CORPUS.glob('[0-9]*.json')}
    for pin in MANIFEST['cases'] + MANIFEST['inputs']:
        raw = (CORPUS / pin['path']).read_bytes()
        assert len(raw) == pin['bytes'] and hashlib.sha256(raw).hexdigest() == pin['sha256']
    assert len(MANIFEST['read_only_proofs']) == len(CASES)
    assert all(p['project_sha_before'] == p['project_sha_after'] for p in MANIFEST['read_only_proofs'])
    assert not (ROOT / 'tools/_capture_node_c7.py').exists()


def test_domain_has_no_io_regex_or_command_execution():
    for p in (ROOT / 'python/modules/scene_model/node_reparent/domain').glob('*.py'):
        for n in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or '']
                assert not {'os', 'pathlib', 'io', 'socket', 'subprocess', 're'} & {s.split('.')[0] for s in names}
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
                assert n.func.id not in {'open', 'eval', 'exec', '__import__'}


def test_poisoned_project_strings_remain_data(monkeypatch, c7_ports):
    record = next(r for r in CASES if r['id'].endswith('commands_are_data'))
    raw, scripts = supplied(record)
    diff, linter = c7_ports['node_diff'], c7_ports['gd_lint']
    def forbidden(*args, **kwargs):
        raise AssertionError('domain executed project data or performed IO')
    with monkeypatch.context() as m:
        for name in ('open', 'eval', 'exec'):
            m.setattr('builtins.' + name, forbidden)
        result = core.prepare_reparent(raw, 'res://main.tscn', 'Old', 'New', scripts, linter, diff)
    assert result == record['expect']['result']


def test_transforms_and_diff_are_consumer_ports_or_formats(monkeypatch, c7_ports):
    from python.formats import gdscript
    record = CASES[1]
    raw, scripts = supplied(record)
    calls = []
    def unchanged(text, pairs):
        calls.append(pairs)
        return text, 0
    monkeypatch.setattr(gdscript, 'reparent_node_paths', unchanged)
    diffs = []
    ordinary = c7_ports['node_diff']
    def diff(before, after):
        diffs.append((before, after))
        return ordinary(before, after)
    result = core.prepare_reparent(raw, 'res://main.tscn', 'Old', 'New', scripts, c7_ports['gd_lint'], diff)
    assert len(calls) == 3 and len(diffs) == 1
    assert result['affected_paths'] == ['res://main.tscn']


@pytest.mark.parametrize('eol', ['\n', '\r\n'])
@pytest.mark.parametrize('final', [False, True], ids=['no-final-eol', 'final-eol'])
def test_later_parent_keeps_node_bodies_and_byte_envelope(eol, final, c7_ports):
    preamble = '[gd_scene format=3]\n[sub_resource type="Animation" id="1"]\n'
    root = '[node name="Root" type="Node3D"]\n'
    moved = '[node name="Moved" type="Node3D" parent="."]\nmetadata/keep = "moved"\n'
    child = '[node name="Child" type="Node3D" parent="Moved"]\nmetadata/keep = "child"\n'
    later = '[node name="Later" type="Node3D" parent="."]\nmetadata/keep = "later"\n'
    tail = '[connection signal="ready" from="Moved/Child" to="." method="notify"]'
    raw = b'\xef\xbb\xbf' + (preamble + root + moved + child + later + tail + ('\n' if final else '')).replace('\n', eol).encode('utf-8')
    expected = b'\xef\xbb\xbf' + (preamble + root + later + moved.replace('parent="."', 'parent="Later"') +
        child.replace('parent="Moved"', 'parent="Later/Moved"') +
        tail.replace('from="Moved/Child"', 'from="Later/Moved/Child"') + ('\n' if final else '')).replace('\n', eol).encode('utf-8')
    result = core.prepare_reparent(raw, 'res://main.tscn', 'Moved', 'Later', {},
                                   c7_ports['gd_lint'], c7_ports['node_diff'])
    assert len(result['files']) == 1 and result['reference_count'] == 3
    file = result['files'][0]
    assert base64.b64decode(file['before_bytes'], validate=True) == raw
    assert base64.b64decode(file['after_bytes'], validate=True) == expected


def test_moved_script_and_node_paths_keep_their_original_targets(c7_ports):
    scene = b'''[gd_scene format=3]
[ext_resource type="Script" path="res://tip.gd" id="1"]
[node name="Root" type="Node"]
[node name="Moved" type="Node" parent="."]
[node name="Tip" type="Node" parent="Moved"]
script = ExtResource("1")
outside = NodePath("../../Observer:position:x")
inside = NodePath("..")
[node name="Observer" type="Node" parent="."]
target = NodePath("../Moved/Tip")
[node name="Later" type="Node" parent="."]
'''
    source = b'''extends Node
func links():
    # get_node("../../Observer")
    var text = 'get_node("../../Observer")'
    var other = owner.get_node("../../Observer")
    var here = get_node("..")
    var missing = get_node("../../Missing")
    var later = $"../../Later"
    return [self.get_node_or_null("../../Observer"), has_node("../.."), get_node("../../Observer" + text)]
'''
    def plan(raw, script, target, parent):
        result = core.prepare_reparent(raw, 'res://main.tscn', target, parent,
            {'res://tip.gd': script}, c7_ports['gd_lint'], c7_ports['node_diff'])
        return [base64.b64decode(item['after_bytes']) for item in result['files']]
    moved, script = plan(scene, source, 'Moved', 'Later')
    assert b'outside = NodePath("../../../Observer:position:x")' in moved
    assert b'inside = NodePath("..")' in moved and b'target = NodePath("../Later/Moved/Tip")' in moved
    assert script == source.replace(b'$"../../Later"', b'$"../.."').replace(
        b'get_node_or_null("../../Observer")', b'get_node_or_null("../../../Observer")').replace(
        b'has_node("../..")', b'has_node("../../..")')
    restored, original_script = plan(moved, script, 'Later/Moved', '.')
    assert b'outside = NodePath("../../Observer:position:x")' in restored
    assert b'target = NodePath("../Moved/Tip")' in restored and original_script == source


def test_shared_script_cannot_change_only_one_owners_reference(c7_ports):
    raw = b'''[gd_scene format=3]
[ext_resource type="Script" path="res://shared.gd" id="1"]
[node name="Root" type="Node"]
[node name="Moved" type="Node" parent="."]
script = ExtResource("1")
[node name="Later" type="Node" parent="."]
script = ExtResource("1")
[node name="Observer" type="Node" parent="."]
'''
    with pytest.raises(ValueError, match='res://shared.gd'):
        core.prepare_reparent(raw, 'res://main.tscn', 'Moved', 'Later',
            {'res://shared.gd': b'extends Node\nvar target = $"../Observer"\n'},
            c7_ports['gd_lint'], c7_ports['node_diff'])
