"""A repair is an explicit, stale-checked ordinary operation proposal, not an effect."""
from copy import deepcopy
from ..api import ModelSafety
from .support import box, core, document


def setup():
    port, service = core(), ModelSafety()
    doc = document(box('support', size=[1, 1, .1]), box('decoration', [0, 0, .05], [.25, .25, .1]))
    report = service.qualify(port, doc)
    index = next(i for i, row in enumerate(report['findings'])
                 if row['code'] == 'contact_unresolved' and row['normals_world'][1][2] > .9)
    return port, service, doc, report, index


def test_smaller_explicit_selection_yields_non_applied_world_translation():
    port, service, doc, report, index = setup()
    before, raw = deepcopy(doc), port.serialize(doc)
    proposal = service.propose_repair(port, doc, report, 'decoration', 'support', index)
    assert proposal['status'] == 'proposed' and proposal['repair_applied'] is False
    assert proposal['source_digest'] == report['source_digest']
    assert proposal['operations'][0]['space'] == 'world'
    assert proposal['operations'][0]['ids'] == ['decoration']
    assert proposal['requires_preview_undo_and_requalification'] is True
    assert port.serialize(doc) == raw and doc == before
    # Only the caller may preview/apply this ordinary transform on a copy.
    candidate = port.apply(doc, proposal['operations'], 'repair_preview')[0]
    assert service.qualify(port, candidate)['qualification'] == 'qualified'


def test_no_auto_selection_arbitrary_priority_or_larger_part_move():
    port, service, doc, report, index = setup()
    assert service.propose_repair(port, doc, report, None, 'support', index)['status'] == 'unavailable'
    assert service.propose_repair(port, doc, report, 'support', 'decoration', index)['status'] == 'unavailable'


def test_stale_or_fabricated_evidence_cannot_supply_a_world_normal():
    port, service, doc, report, index = setup()
    newer = port.apply(doc, [dict(op='transform', ids=['decoration'], kind='translate',
        space='world', value=[0, 0, .01])], 'change')[0]
    assert service.propose_repair(port, newer, report, 'decoration', 'support', index)['reason'] == 'stale_source'
    report['findings'][index]['normals_world'] = [[1, 0, 0], [1, 0, 0]]
    assert service.propose_repair(port, doc, report, 'decoration', 'support', index)['reason'] == 'unmatched_finding'


def test_proposal_does_not_call_apply_even_on_a_supplied_port():
    port, service, doc, report, index = setup()
    class NoApply:
        def __getattr__(self, name):
            if name == 'apply':
                raise AssertionError('a repair proposal must have no apply effect')
            return getattr(port, name)
    proposal = service.propose_repair(NoApply(), doc, report, 'decoration', 'support', index)
    assert proposal['status'] == 'proposed'
