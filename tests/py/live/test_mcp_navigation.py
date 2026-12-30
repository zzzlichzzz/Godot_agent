"""Coordinates on labelled mixed scripts over stdio, including inaccessible references."""
import json
from pathlib import Path

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, ok, physical

pytestmark = [pytest.mark.needs_live,
              pytest.mark.parametrize('feedback_executable', [False, True], indirect=True,
                                      ids=['source', 'installed-exe'])]
CASE = json.loads((Path(__file__).resolve().parents[3] / 'fixtures/corpus/code_intel/gameplay/navigation.json').read_bytes())


@pytest.fixture
def scripts(mcp):
    client, project = mcp
    for name, text in CASE['files'].items():
        (project / name).write_bytes(text.replace('\n', '\r\n').encode())
    client.rpc('initialize', protocolVersion='2025-11-25')
    return client, project


@pytest.mark.parametrize('name,missing', [('Hero.gd', 'fake'), ('Outer.cs', 'Fake')])
def test_all_real_methods_and_exact_spans(scripts, name, missing):
    client, root = scripts
    before = physical(root)
    expected = CASE[name.split('.')[1]]
    path = 'res://' + name
    assert ok(client, 'functions', path=path, format='full')['names'] == expected['names']
    names = list(dict.fromkeys(expected['names'])) + [missing]
    answer = ok(client, 'functions', path=path, names=names, format='full')
    lines = CASE['files'][name].splitlines()
    assert answer['missing'] == [missing]
    assert answer['functions'] == [dict(name=n, start_line=a, end_line=b, snippet='\n'.join(lines[a-1:b]))
                                   for n, (a, b) in zip(expected['names'], expected['spans'], strict=True)]
    assert physical(root) == before


def test_direct_dynamic_and_uncertain_calls(scripts):
    client, root = scripts
    (root / 'Big.gd').write_bytes(b'extends Node\n#' + b'a' * (530 * 1024) + b'\nfunc late():\n    apply_boost(3)\n')
    before = physical(root)

    def places(kind, name, **args):
        result = ok(client, 'usages', kind=kind, old_name=name, **args)
        assert not result.get('incomplete')
        for row in result['usages']:
            assert row['link'] and (row['confidence'] == 'proven' or row['note'])
            if row['confidence'] == 'dynamic':
                line = CASE['files'][row['path'][6:]].splitlines()[row['line']-1]
                assert line[row['column']-1:].startswith('"' + name + '"')
        return [(row['path'][6:], row['line'], row['confidence']) for row in result['usages']]

    assert places('function', 'apply_boost') == [
        ('Big.gd', 4, 'probable'), ('Caller.gd', 3, 'probable'), ('Hero.gd', 19, 'proven'),
        ('Hero.gd', 25, 'proven'), ('Hero.gd', 26, 'dynamic'), ('Use.gd', 3, 'dynamic'),
        ('Use.gd', 4, 'dynamic'), ('Use.gd', 6, 'dynamic')]
    assert places('signal', 'boosted') == [('Hero.gd', 2, 'proven'), ('Hero.gd', 22, 'proven'),
                                           ('Hero.gd', 27, 'proven'), ('Use.gd', 7, 'dynamic')]
    assert places('function', 'Scale', declaration='res://Outer.cs:5:16') == [
        ('Caller.gd', 4, 'probable'), ('Outer.cs', 5, 'proven'), ('Outer.cs', 13, 'probable')]
    analysis = ok(client, 'analyze_rename', kind='function', old_name='apply_boost', new_name='change_boost')
    assert analysis['dynamic_count'] == 4 and analysis['affected_paths'] == ['res://Hero.gd']
    assert physical(root) == before


@pytest.mark.parametrize('suffix', ['gd', 'tscn'])
def test_partial_index_with_explicit_locator_cannot_clear_a_rename(scripts, suffix):
    client, root = scripts
    (root / ('Oversize.' + suffix)).write_bytes(b'#' + b'x' * (6 * 1024 * 1024) + b'\n')
    before = physical(root)
    locator = dict(kind='function', old_name='apply_boost', declaration='res://Hero.gd:19')
    assert ok(client, 'usages', **locator)['incomplete'] is True
    refusal = call(client, 'analyze_rename', **locator, new_name='change_boost', allow_unverified=True)
    assert not refusal['ok'] and refusal['kind'] == 'invalid_input'
    assert 'непол' in refusal['message'].lower() and 'result' not in refusal
    assert physical(root) == before
