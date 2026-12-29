"""No count-only substitution, duplication or incomplete native evidence."""
import importlib.util
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('native_junit_gate', ROOT / 'tools/check_native_junit.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def report(tmp_path, scope='dock', mutate=lambda nodes: None):
    root = ET.Element('testsuites'); suite = ET.SubElement(root, 'testsuite')
    nodes = []
    for identity in gate.EXPECTED[scope]:
        cls, name = identity.split('::')
        nodes.append(ET.SubElement(suite, 'testcase', classname=cls, name=name))
    mutate(nodes)
    path = tmp_path / 'junit.xml'; ET.ElementTree(root).write(path, encoding='utf-8')
    return path


@pytest.mark.parametrize('scope,count', [('dock', 21), ('archive', 1), ('dotnet', 12)])
def test_complete_named_cases_are_accepted(tmp_path, scope, count):
    assert gate.validate(report(tmp_path, scope), scope) == count


@pytest.mark.parametrize('skip', [False, True])
def test_dotnet_requires_the_installed_game_and_all_roslyn_cases(tmp_path, skip):
    def mutate(nodes):
        game, = [node for node in nodes if node.get('classname') == 'tests.py.live.dotnet_installed_rename']
        assert game.get('name') == 'test_installed_rename_runs_game_and_rejects_conflicting_rollback'
        negative = [node for node in nodes if 'test_unverified_class' in node.get('name')]
        assert len({node.get('name') for node in negative}) == 10
        if skip:
            ET.SubElement(negative[0], 'skipped')
        else:
            game.attrib.update(negative[0].attrib)

    path = report(tmp_path, 'dotnet', mutate)
    with pytest.raises(ValueError, match='skipped' if skip else 'identity mismatch'):
        gate.validate(path, 'dotnet')


def test_live_input_is_required_exactly_once_in_the_dock_evidence(tmp_path):
    identity = ('tests.py.live.test_busy_turn_dock::'
                'test_open_deepseek_chat_mirrors_draft_without_sending')
    assert gate.EXPECTED['dock'].count(identity) == 1
    path = report(tmp_path)
    root = ET.parse(path)
    suite = root.find('.//testsuite')
    for node in list(suite):
        if node.get('classname') + '::' + node.get('name') == identity:
            suite.remove(node)
    root.write(path, encoding='utf-8')
    with pytest.raises(ValueError, match='identity mismatch'):
        gate.validate(path, 'dock')


def test_bundled_runtime_lease_is_required_exactly_once_in_dock_evidence(tmp_path):
    identity = ('tests.py.live.test_bundled_mcp_update::'
                'test_installed_mcp_holds_lease_and_helper_waits_before_any_write')
    assert gate.EXPECTED['dock'].count(identity) == 1
    path = report(tmp_path)
    root = ET.parse(path)
    suite = root.find('.//testsuite')
    for node in list(suite):
        if node.get('classname') + '::' + node.get('name') == identity:
            suite.remove(node)
    root.write(path, encoding='utf-8')
    with pytest.raises(ValueError, match='identity mismatch'):
        gate.validate(path, 'dock')


@pytest.mark.parametrize('tag', ['skipped', 'failure', 'error'])
def test_non_success_is_rejected(tmp_path, tag):
    path = report(tmp_path, mutate=lambda nodes: ET.SubElement(nodes[0], tag))
    with pytest.raises(ValueError, match='skipped, failed or errored'):
        gate.validate(path, 'dock')


@pytest.mark.parametrize('replacement', ['unrelated-test', 'duplicate'])
def test_same_count_cannot_replace_required_case(tmp_path, replacement):
    def mutate(nodes):
        nodes[0].set('name', nodes[1].get('name') if replacement == 'duplicate' else replacement)
    with pytest.raises(ValueError, match='identity mismatch'):
        gate.validate(report(tmp_path, mutate=mutate), 'dock')


def test_empty_or_malformed_evidence_is_rejected(tmp_path):
    path = tmp_path / 'junit.xml'
    for raw in (b'<testsuites/>', b'not xml'):
        path.write_bytes(raw)
        with pytest.raises((ValueError, ET.ParseError)):
            gate.validate(path, 'dock')
