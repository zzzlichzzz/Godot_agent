"""SEC-RN1: spelling repair is bounded, read-only, and never a new dispatcher."""
from types import SimpleNamespace

import pytest

from python.kernel.errors import AppError
from python.modules.assistant.shared import read_spellings as names
from python.modules.assistant.write.operations import turn


@pytest.mark.parametrize('name', [None, {}, '', 'a' * 65, 'rеad_file', 'read\nfile',
                                 'read_file()', 'exec', 'command', 'patch_flie',
                                 'write_file', 'searchh_porject'])
def test_invalid_or_unrelated_names_stay_unrecognized(name):
    assert names.canonical_read_name(name) is None


def test_valid_names_have_no_search_and_repeated_typos_are_cached(monkeypatch):
    names._similar.cache_clear()
    comparisons = []
    original = names._one_edit
    def counted(left, right):
        comparisons.append((left, right))
        return original(left, right)
    monkeypatch.setattr(names, '_one_edit', counted)
    for _ in range(1000):
        assert names.canonical_read_name('read_file') == 'read_file'
    assert not comparisons
    for _ in range(1000):
        assert names.canonical_read_name('read_flie') == 'read_file'
    assert len(comparisons) == len(names.READ_ACTIONS)
    assert names._similar.cache_info().maxsize == 128
    names._similar.cache_clear()


def test_equal_distance_is_not_a_choice(monkeypatch):
    names._similar.cache_clear()
    monkeypatch.setattr(names, 'READ_ACTIONS', {'read_file': (), 'reed_file': ()})
    try:
        assert names.canonical_read_name('raed_file') is None
    finally:
        names._similar.cache_clear()


def test_registered_operation_is_never_reinterpreted_as_read(monkeypatch):
    monkeypatch.setattr(turn, 'system_prompt', lambda *a, **kw: '')
    monkeypatch.setattr(turn, 'canonical_read_name',
                        lambda name: pytest.fail('Registered operation reached spelling repair'))
    gateway = SimpleNamespace(approved_read=SimpleNamespace(get=lambda: None),
        send=lambda *a, **kw: dict(action={'action': 'read_files_content'}, done=True))
    ctx = SimpleNamespace(port=lambda name: gateway, registry={'read_files_content': object()})
    with pytest.raises(AppError) as caught:
        turn.call({'text': 'fixture', 'max_turns': 1}, ctx)
    assert caught.value.kind == 'denied'
