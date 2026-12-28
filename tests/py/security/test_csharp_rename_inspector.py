"""Portable regression cases for the boundary to the fixed Roslyn inspector."""
import json
import subprocess

import pytest

from python.kernel.errors import AppError
from python.substrate.engine import csharp_rename as inspector
from tests.py.security.test_csharp_transfer import RENAME, populate
from tests.py.transfer_t1.test_write import client, physical


def test_non_bmp_offsets_are_utf16_and_preserve_other_bytes(monkeypatch):
    source = '/* 🚀 */ partial class Hero { public Hero() {} } // Hero\r\n'
    sources = {'Other.cs': 'class Other {}', 'Hero.cs': source}

    def offsets(work, data):
        assert not list(work.iterdir())
        assert json.loads(data) == dict(Old='Hero', New='Champion', Sources=list(sources.values()), Index=1)
        return [[], [source.index('Hero') + 1, source.index('Hero()') + 1]]

    monkeypatch.setattr(inspector, '_run', offsets)
    assert inspector.rename_type(sources, 'Hero.cs', 'Champion.cs') == {
        'Hero.cs': (source.replace('Hero', 'Champion', 2), 2)}


@pytest.mark.parametrize('output', [None, [], [[]], [[0], []], [[True]], [[-1]], [[0, 0]], [[2]], [[0, 1]], ['0']])
def test_corrupt_spans_never_produce_edits(monkeypatch, output):
    monkeypatch.setattr(inspector, '_run', lambda *_: output)
    with pytest.raises(AppError, match='Roslyn'):
        inspector.rename_type({'Hero.cs': 'Hero'}, 'Hero.cs', 'Champion.cs')


@pytest.mark.parametrize('name', ['1Bad', 'Bad Name', 'Old.Type', 'Taken', 'Класс'])
def test_unsupported_or_occupied_file_stem_never_starts_analyzer(monkeypatch, name):
    monkeypatch.setattr(inspector, '_run', lambda *_: pytest.fail('unexpected compiler'))
    with pytest.raises(AppError) as failure:
        inspector.rename_type({'Hero.cs': '', 'Taken.cs': ''}, 'Hero.cs', name + '.cs')
    assert failure.value.kind == 'invalid_input'


def test_project_supplied_metadata_is_never_used(tmp_path, monkeypatch):
    fake = tmp_path / 'GodotSharp/Api/Release/GodotSharp.dll'
    fake.parent.mkdir(parents=True)
    fake.write_bytes(b'wrong reference assembly')
    editor = tmp_path / 'engine'
    editor.touch()
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', str(editor))
    monkeypatch.setattr(inspector, '_install', lambda *_: pytest.fail('unexpected compiler'))
    with pytest.raises(AppError) as failure:
        inspector.rename_type({'Hero.cs': 'Hero'}, 'Hero.cs', 'Champion.cs')
    assert failure.value.kind == 'unavailable'


@pytest.mark.parametrize('reason', [FileNotFoundError(), subprocess.TimeoutExpired('inspector', 20)])
def test_missing_or_timed_out_analyzer_refuses_without_wal(client, monkeypatch, reason):
    agent, project, state = client
    populate(project)
    before = physical(project)

    def failed(*args):
        raise reason

    monkeypatch.setattr(inspector, '_run', failed)
    reply = agent.call('assistant_plan', dict(action=RENAME))
    assert reply.get('kind') == 'unavailable' and 'Roslyn' in reply['message'], reply
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))
