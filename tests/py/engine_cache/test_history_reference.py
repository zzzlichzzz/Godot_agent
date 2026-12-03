import json
import os
from contextlib import nullcontext
from pathlib import Path

import pytest
from tests.py.engine_cache.observations import attempt,cases,observe,references
from tests.py.engine_cache.journal_capture import ATOMIC_INPUTS,captured_atomic_journal
from tests.py.engine_cache.storage_path_capture import STORAGE_SUFFIXES,transport_storage_metadata
from tests.py.engine_cache.history_stream_capture import STREAM_INPUTS,captured_history_stream
from tests.py.engine_cache.history_host_capture import DUPLICATE_INPUTS,ERROR_IDS,captured_duplicate_input,transport_history_error

ROWS=cases('history')
@pytest.mark.parametrize('row',ROWS,ids=lambda row:row['id'])
def test_history_corpus(row,tmp_path):
    sandbox=tmp_path/row['id']
    capture=captured_atomic_journal(row,sandbox) if row['id'] in ATOMIC_INPUTS else nullcontext()
    if row['id'] in STREAM_INPUTS:
        capture=captured_history_stream(row,sandbox)
    elif row['id'] in DUPLICATE_INPUTS:
        capture=captured_duplicate_input(row,sandbox)
    with capture:
        actual=observe(row['input'],sandbox)
    if row['id'] in STORAGE_SUFFIXES:
        actual=transport_storage_metadata(row,actual,source_separator=os.sep,target_separator='\\')
    if row['id'] in ERROR_IDS:
        native=actual
        dialect='windows' if os.name=='nt' else 'posix'
        actual=transport_history_error(row,native,source_dialect=dialect,target_dialect='windows')
        assert transport_history_error(row,actual,source_dialect='windows',target_dialect=dialect)==native
    assert actual==row['expected']
    result=actual['result']
    if row['input']['action']=='save':
        assert result['legacy_preserved'] and result['owned_temps_left']==[]
        if row['input'].get('failure'):
            assert result['preserved']
        else:
            assert [event['op'] for event in result['events']]==['fsync','replace']
            assert result['events'][1]['temporary'] and result['events'][1]['same_parent']
    if row['input']['action']=='record_failure':
        assert result['journal_preserved'] and result['snapshots_left']==result['temps_left']==[]
    if row['input']['action']=='batch_failure':
        assert result['first'][0] is False and result['retained']['journal_preserved']
        assert result['retry'][0] is True and result['journal']==[]


def test_save_with_real_open_reader(tmp_path):
    """POSIX replaces an open file; Windows' real reader denies deletion."""
    sandbox = tmp_path/'reader'
    project = sandbox/'project'
    project.mkdir(parents=True)
    entries = [dict(id='open-reader', type='patch_file', path='res://A.txt', committed=False)]
    with references(sandbox) as (modules, _):
        storage = modules['history_manager']
        storage.set_storage_dir(str(sandbox/'user'))
        journal = Path(storage._journal_path(str(project)))
        journal.write_bytes(b'[]')
        legacy = journal.with_name('journal.json.tmp')
        legacy.write_bytes(b'foreign-owned')
        with journal.open('rb') as reader:
            result = attempt(storage._save_journal, str(project), entries)
            assert reader.read() == b'[]'
            if os.name == 'nt':
                assert isinstance(result, PermissionError), result
                assert journal.read_bytes() == b'[]'
            else:
                assert result is None, result
                assert json.loads(journal.read_text(encoding='utf-8')) == entries
        assert legacy.read_bytes() == b'foreign-owned'
        assert list(journal.parent.glob('.journal-*')) == []
