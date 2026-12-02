"""Only two frozen Kimi DOM cases acquire raw action-origin provenance."""
from copy import deepcopy
import hashlib
import json

import pytest

from tests.py.browser import parser_revision as revision


@pytest.mark.parametrize('entry', revision.MANIFEST['cases'], ids=lambda entry: entry['id'])
def test_current_expectation_preserves_every_historical_field(entry):
    original = deepcopy(entry)
    expected = revision.current_expected(entry)
    if entry['id'] in revision.SOURCES:
        raw = (revision.ROOT / 'fixtures/corpus/browser/runtime' / entry['file']).read_bytes()
        assert len(raw) == entry['bytes'] and hashlib.sha256(raw).hexdigest() == entry['sha256']
        assert expected['answer'].pop('source') == json.loads(raw)['dom'].strip()
    assert expected == entry['expected']
    assert entry == original


@pytest.mark.parametrize('case_id', revision.SOURCES)
@pytest.mark.parametrize('field', ('expected', 'sha256', 'file'))
def test_source_extension_refuses_rebound_original_case(case_id, field):
    entry = deepcopy(revision.ORIGINALS[case_id])
    entry[field] = {} if field == 'expected' else 'unauthorized'
    with pytest.raises(ValueError, match='case was changed'):
        revision.current_expected(entry)


def test_source_extension_is_limited_to_the_reviewed_dom_cases():
    assert set(revision.SOURCES) == {'kimi-dom-0', 'kimi-dom-2'}
