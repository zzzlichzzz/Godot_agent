"""editing.split_gd live acceptance: project add-on loading and public wrappers."""
import os
import subprocess
from pathlib import Path

import pytest

from python.modules.editing.split_gd.domain import core, engine, inventory, text
from tests.py.live.test_mcp_feedback import call, mcp, ok


pytestmark = [pytest.mark.needs_live,
              pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                                      ids=['source', 'installed-exe'])]
UID = 'uid://phn60tu6og1l'
ADDON = '.'
DONOR_REL = 'donor.gd'
DONOR_PATH = 'res://donor.gd'


def snapshot(project):
    return {p.relative_to(project).as_posix(): p.read_bytes()
            for p in project.rglob('*') if p.is_file() and '.godot' not in p.relative_to(project).parts}


def write_addon(project, donor, plugin):
    addon = project / ADDON
    (project / 'project.godot').write_bytes(
        b'config_version=5\n[application]\nconfig/name="split_gd probe"\n'
        b'[editor_plugins]\nenabled=PackedStringArray("res://plugin.cfg")\n')
    (addon / 'plugin.cfg').write_bytes(
        b'[plugin]\nname="split_gd probe"\ndescription=""\nauthor="test"\nversion="1"\n'
        b'script="plugin.gd"\n')
    (addon / 'plugin.gd').write_bytes(plugin.encode())
    (addon / 'donor.gd').write_bytes(donor.encode())
    (addon / 'donor.gd.uid').write_bytes((UID + '\n').encode())


def run_editor(project, marker):
    binary = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    assert binary.is_file(), 'an explicit Godot editor binary is required'
    cp = subprocess.run([str(binary), '--headless', '--editor', '--path', str(project), '--quit'],
                        capture_output=True, text=True, encoding='utf-8', errors='replace',
                        env=os.environ.copy(), timeout=90)
    output = cp.stdout + cp.stderr
    assert cp.returncode == 0 and marker in output, output[-5000:]
    assert 'SCRIPT ERROR:' not in output and 'SPLIT_PROBE_BAD' not in output, output[-5000:]


def public_plan(client, project, donor_path, groups):
    answer = ok(client, 'split_gd_plan', path=donor_path, groups=groups, target_lines=1100)
    addon = project / ADDON
    donor_rel = answer['donor']
    raw = (addon / donor_rel).read_bytes()
    source = text.decode(raw)
    facts = inventory.file_inventory(source)
    methods, props = engine.api({}, facts['extends'] or 'Control')
    generated = core.prepare(donor_rel, source, facts, methods, props, answer['groups'], answer['target_lines'])
    projected = core.plan(donor_rel, source, facts, methods, props, answer['groups'], answer['target_lines'],
                          newline=answer['newline'])
    assert projected == answer
    (addon / donor_rel).write_bytes(generated['donor_content'].encode('utf-8'))
    for module in generated['modules']:
        (addon / module['rel']).write_bytes(module['content'].encode('utf-8'))
    return generated


def test_split_addon_preserves_uid_public_call_signal_and_cross_module_dependency(mcp):
    client, project = mcp
    client.rpc('initialize', protocolVersion='2025-11-25')
    donor = ('@tool\nextends RefCounted\nclass_name SplitDonor\nsignal completed(value: int)\n'
             'const BASE = 2\nvar total = 0\n'
             'func add_value(amount: int = 7) -> int:\n\ttotal += amount\n'
             '\tcompleted.emit(total)\n\treturn finish(total)\n'
             'func finish(value: int) -> int:\n\treturn value * BASE\n')
    plugin = ('@tool\nextends EditorPlugin\nconst DONOR = preload("' + UID + '")\n'
              'func _enter_tree():\n\tvar receiver = DONOR.new()\n\tvar seen = []\n'
              '\treceiver.completed.connect(func(value): seen.append(value))\n'
              '\tvar result = receiver.add_value()\n'
              '\tif result != 14 or seen != [7]:\n'
              '\t\tpush_error("SPLIT_PROBE_BAD:%s:%s" % [seen, result])\n'
              '\telse:\n\t\tprint("SPLIT_PROBE:%s:%s" % [seen[0], result])\n')
    write_addon(project, donor, plugin)
    run_editor(project, 'SPLIT_PROBE:7:14')
    # Godot may create a UID sidecar while first scanning the plug-in. Pin
    # the project after that normal engine setup and before the read-only plan.
    before = snapshot(project)
    groups = [{'module': 'part_one', 'funcs': ['add_value']},
              {'module': 'part_two', 'funcs': ['finish']}]
    public = ok(client, 'split_gd_plan', path=DONOR_PATH, groups=groups, target_lines=1100)
    assert snapshot(project) == before, 'planning wrote into the add-on'
    assert {row['name'] for row in public['wrappers']} == {'add_value', 'finish'}
    assert public['modules'] == [{'rel': 'part_one.gd', 'const': 'PartOne', 'funcs': ['add_value'], 'lines': 14},
                                 {'rel': 'part_two.gd', 'const': 'PartTwo', 'funcs': ['finish'], 'lines': 15}]
    generated = public_plan(client, project, DONOR_PATH, groups)
    addon = project / ADDON
    assert (addon / DONOR_REL).read_bytes() != before[DONOR_REL]
    assert (addon / 'donor.gd.uid').read_bytes() == before['donor.gd.uid']
    assert 'return panel.finish(panel.total)' in generated['modules'][0]['content']
    assert 'panel.completed.emit(panel.total)' in generated['modules'][0]['content']
    run_editor(project, 'SPLIT_PROBE:7:14')


def test_split_preserves_cyclic_call_dependency_and_refuses_unsupported_shape(mcp):
    client, project = mcp
    client.rpc('initialize', protocolVersion='2025-11-25')
    cycle = ('@tool\nextends RefCounted\nclass_name SplitCycle\n'
             'func first() -> int:\n\treturn second()\n'
             'func second() -> int:\n\treturn first()\n')
    plugin = ('@tool\nextends EditorPlugin\nconst DONOR = preload("' + UID + '")\n'
              'func _enter_tree():\n\tvar instance = DONOR.new()\n'
              '\tprint("SPLIT_CYCLE_LOADED:%s" % (instance != null))\n')
    write_addon(project, cycle, plugin)
    run_editor(project, 'SPLIT_CYCLE_LOADED:true')
    groups = [{'module': 'first_part', 'funcs': ['first']},
              {'module': 'second_part', 'funcs': ['second']}]
    public = ok(client, 'split_gd_plan', path=DONOR_PATH, groups=groups, target_lines=1100)
    before = snapshot(project)
    generated = public_plan(client, project, DONOR_PATH, groups)
    assert 'return panel.second()' in generated['modules'][0]['content']
    assert 'return panel.first()' in generated['modules'][1]['content']
    assert (project / 'donor.gd.uid').read_bytes() == before['donor.gd.uid']
    run_editor(project, 'SPLIT_CYCLE_LOADED:true')

    unsupported = project / 'unsupported.gd'
    unsupported.write_bytes(b'extends RefCounted\n@rpc("any_peer")\nfunc remote_call() -> void:\n\tpass\n')
    unchanged = snapshot(project)
    reply = call(client, 'split_gd_plan', path='res://unsupported.gd',
                 groups=[{'module': 'unsupported_part', 'funcs': ['remote_call']}], target_lines=1100)
    assert not reply['ok'] and reply['kind'] == 'invalid_input' and 'аннотации' in reply['message'], reply
    assert snapshot(project) == unchanged
