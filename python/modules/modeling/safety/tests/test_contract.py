"""Refusal, structural port and independent output-bound regressions."""
import json
import pytest
from ..api import ModelSafety
from .support import box, core, document


@pytest.mark.parametrize('declaration', [{}, '', False, 0, 'hinge', [None], [dict(group='a')]])
def test_malformed_motion_never_silently_becomes_a_static_qualification(declaration):
    report = ModelSafety().qualify(core(), document(box('a')), motions=declaration)
    assert report['qualification'] == 'unverified'
    assert any(r['code'] == 'unsupported_motion' for r in report['reasons'])


def test_independent_report_size_budget_with_many_addressed_failures():
    doc = document(*(box('part_' + str(i)) for i in range(6)))
    report = ModelSafety().qualify(core(), doc, budgets={'max_report_bytes': 4096})
    assert report['qualification'] == 'unsafe'
    assert len(json.dumps(report, sort_keys=True, separators=(',', ':')).encode()) <= 4096
    assert report['findings_truncated'] is True


def test_many_unsupported_materials_still_respect_small_report_budget():
    doc = document(box('a'))
    original = doc['materials'][0]
    doc['materials'] += [dict(original, id='unsupported_' + str(i), color=[1, 1, 1, .5]) for i in range(32)]
    report = ModelSafety().qualify(core(), doc, budgets={'max_report_bytes': 4096})
    assert report['document_valid'] is True and report['qualification'] == 'unverified'
    assert len(json.dumps(report, sort_keys=True, separators=(',', ':')).encode()) <= 4096


def test_invalid_budget_is_unknown_validity_not_an_invalid_source_claim():
    report = ModelSafety().qualify(core(), document(box('a')), budgets={'max_pairs': -1})
    assert report['qualification'] == 'unverified' and report['document_valid'] is None


def test_public_core_mesh_calls_are_paged_to_one_hundred():
    real = core()
    doc = document(*(box('part_' + str(i), [0, 0, 0]) for i in range(101)))
    class Paged:
        def __getattr__(self, name):
            return getattr(real, name)

        def meshes(self, document, ids, relative_to='world'):
            assert len(ids) <= 100 and relative_to == 'world'
            return real.meshes(document, ids, relative_to)
    report = ModelSafety().qualify(Paged(), doc, budgets={'max_triangles': 1300, 'max_pairs': 0})
    assert report['qualification'] == 'unverified'
    assert report['budget_used']['max_elements'] == 101
