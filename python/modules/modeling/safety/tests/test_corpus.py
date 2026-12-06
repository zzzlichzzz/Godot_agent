"""Four hand-enumerated pure-owner fixtures, using both public manifest ports."""
import json
from pathlib import Path
import pytest
from ..module import MODULE
from .support import core

CASES = json.loads((Path(__file__).resolve().parents[5]/'fixtures/corpus/modeling/safety/cases.json').read_text('utf-8'))


@pytest.mark.parametrize('case', CASES, ids=[row['id'] for row in CASES])
def test_public_port_corpus(case):
    port = core()
    doc = port.apply(port.new('corpus_safety'), case['operations'], 'corpus_fixture')[0]
    service = MODULE.port_factories['modeling_safety'](None)
    before = port.serialize(doc)
    report = service.qualify(port, doc, motions=case.get('motions'))
    assert report['qualification'] == case['qualification']
    assert report['document_valid'] is case['document_valid']
    assert report['coverage']['complete'] is case['coverage_complete']
    if 'reason' in case:
        assert case['reason'] in {r['code'] for r in report['reasons']}
    if 'finding' in case:
        assert case['finding'] in {r['code'] for r in report['findings']}
    if 'coverage_method' in case:
        assert report['coverage']['method'] == case['coverage_method']
    assert report['renderer_evidence'] == 'not_attested'
    assert port.serialize(doc) == before
