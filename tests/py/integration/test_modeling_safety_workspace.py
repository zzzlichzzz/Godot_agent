"""Manual safety integration through the real assembled registry and WAL stores."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import pytest
from tests.py.integration.test_modeling_workspace import assembled, invoke, new

PROFILE = 'godot463_compatibility_v1'


def call(agent, ports, **args):
    with ports['modeling_manual'].grant():
        return agent.call('modeling_workspace', args)


def scene(tmp_path, *, separated=False, locked=False, hinge=False):
    agent, ports = assembled(tmp_path)
    identity = new(agent, ports)['identity']
    operations = [
        dict(op='add', id='reference', type='box', geometry=dict(size=[.5, .5, .5])),
        dict(op='add', id='decor', type='box', position=[0, 0, -1 if separated else -.1875],
             geometry=dict(size=[.125, .125, .125]), locked=locked),
        dict(op='add', id='untouched', type='box', position=[1.25, 0, 0],
             geometry=dict(size=[.125, .125, .125]))]
    if hinge:
        operations.append(dict(op='add', id='hinge', type='group'))
    invoke(agent, ports, action='batch', identity=identity, expected_revision=0,
           request_id='fixture', operations=operations)
    return agent, ports, identity


def report_args(identity, **extra):
    return dict(action='safety_report', identity=identity, expected_revision=1, **extra)


def repair_args(identity, **extra):
    return dict(action='safety_repair_prepare', identity=identity, expected_revision=1,
                request_id='repair', selected_id='decor', reference_id='reference',
                finding_index=0, **extra)


def checkpoint(ports, identity):
    return ports['modeling_store'].load(identity['model_id'])


def project_bytes(tmp_path):
    return {str(p.relative_to(tmp_path/'project')): p.read_bytes()
            for p in (tmp_path/'project').rglob('*') if p.is_file()}


def test_report_whole_document_source_binding_and_no_effects(tmp_path):
    agent, ports, identity = scene(tmp_path)
    before, files = checkpoint(ports, identity), project_bytes(tmp_path)
    result = invoke(agent, ports, **report_args(identity))
    report = result['report']
    assert result['identity'] == identity and result['revision'] == 1
    assert report['document_valid'] is True and report['qualification'] == 'unsafe'
    assert report['claim'] == 'conditional_world_baked_numeric_model'
    assert report['renderer_evidence'] == 'not_attested'
    assert result['renderer_qualification'] == 'unverified'
    assert report['source_digest'] == sha256(ports['modeling_core'].serialize(
        before['session']['document'])).hexdigest()
    assert invoke(agent, ports, **report_args(identity)) == result
    assert checkpoint(ports, identity) == before and project_bytes(tmp_path) == files
    assert ports['modeling_drafts'].ids() == []


@pytest.mark.parametrize('safety_request,reason', [
    ({'profile': 'unknown'}, 'unknown_profile'),
    ({'motions': [{'group': 'missing', 'axis': 'z', 'min_deg': 0, 'max_deg': 90}]}, 'unsupported_motion'),
    ({'budgets': {'max_triangles': 0}}, 'analysis_budget_exhausted'),
    ({'budgets': {'max_pairs': -1}}, 'invalid_budgets'),
    ({'budgets': {'unknown': 1}}, 'invalid_budgets')])
def test_unsupported_inputs_are_bound_unverified_not_internal(tmp_path, safety_request, reason):
    agent, ports, identity = scene(tmp_path, separated=True)
    before = checkpoint(ports, identity)
    result = invoke(agent, ports, **report_args(identity, safety_request=safety_request))
    report = result['report']
    assert report['qualification'] == 'unverified' and report['document_valid'] is True
    assert report['source_digest'] == sha256(ports['modeling_core'].serialize(
        before['session']['document'])).hexdigest()
    codes = {row['code'] for row in report['reasons']}
    assert reason in codes or (reason == 'unsupported_motion' and 'invalid_motion' in codes)
    assert result['renderer_qualification'] == 'unverified'
    assert checkpoint(ports, identity) == before


def test_repair_is_immutable_previewable_reject_has_no_working_effect(tmp_path):
    agent, ports, identity = scene(tmp_path)
    before, files = checkpoint(ports, identity), project_bytes(tmp_path)
    args = repair_args(identity)
    result = invoke(agent, ports, **args)
    assert result['origin'] == 'safety_repair' and result['state'] == 'DRAFT'
    assert result['draft_id'].startswith('repair_') and len(result['draft_id']) <= 64
    assert result['base_revision'] == 1
    assert result['base_digest'] == result['source_digest']
    assert result['before_report']['qualification'] == 'unsafe'
    assert result['candidate_report']['renderer_evidence'] == 'not_attested'
    assert result['renderer_qualification'] == 'unverified'
    assert result['operations'][0]['ids'] == ['decor']
    assert invoke(agent, ports, **args) == result
    draft = ports['modeling_drafts'].load(result['draft_id'])
    assert draft['create'] == args and draft['origin'] == 'safety_repair'
    assert draft['safety']['safety_request'] == dict(profile=PROFILE, motions=[], budgets={})
    preview = invoke(agent, ports, action='draft_state', identity=identity, draft_id=result['draft_id'])
    assert preview['origin'] == 'safety_repair' and preview['safety'] == draft['safety']
    assert preview['stale'] is False
    rows = invoke(agent, ports, action='draft_read', identity=identity, draft_id=result['draft_id'],
                  query=dict(view='elements', ids=['decor', 'reference', 'untouched'], fields=['id', 'position']))
    assert len(rows['items']) == 3
    meshes = invoke(agent, ports, action='draft_meshes', identity=identity,
                    draft_id=result['draft_id'], ids=['decor'])
    assert len(meshes['meshes']) == 1
    assert checkpoint(ports, identity) == before and project_bytes(tmp_path) == files
    reject = dict(action='draft_reject', identity=identity, expected_revision=1,
                  request_id='reject', draft_id=result['draft_id'])
    assert invoke(agent, ports, **reject)['state'] == 'REJECTED'
    assert invoke(agent, ports, **reject)['state'] == 'REJECTED'
    assert invoke(agent, ports, **args) == result
    assert checkpoint(ports, identity) == before and project_bytes(tmp_path) == files


def test_accept_replay_one_undo_and_postaccept_requalification(tmp_path):
    agent, ports, identity = scene(tmp_path)
    before, files = checkpoint(ports, identity), project_bytes(tmp_path)
    prepared = invoke(agent, ports, **repair_args(identity))
    restarted, fresh = assembled(tmp_path)
    assert invoke(restarted, fresh, **repair_args(identity)) == prepared
    args = dict(action='draft_accept', identity=identity, expected_revision=1,
                request_id='accept', draft_id=prepared['draft_id'])
    result = invoke(restarted, fresh, **args)
    assert result['state'] == 'ACCEPTED' and result['revision'] == 2
    assert result['origin'] == 'safety_repair'
    report = invoke(restarted, fresh, action='safety_report', identity=identity, expected_revision=2)
    assert result['safety_report'] == report['report']
    assert result['renderer_qualification'] == 'unverified'
    current = checkpoint(fresh, identity)
    assert len(current['session']['undo']) == len(before['session']['undo']) + 1
    old = {e['id']: e for e in before['session']['document']['elements']}
    changed = {e['id']: e for e in current['session']['document']['elements']}
    assert changed['reference'] == old['reference'] and changed['untouched'] == old['untouched']
    assert changed['decor'] != old['decor']
    assert invoke(restarted, fresh, **args) == result and checkpoint(fresh, identity) == current
    invoke(restarted, fresh, action='undo', identity=identity, expected_revision=2, request_id='undo-repair')
    undone = checkpoint(fresh, identity)['session']['document']
    assert dict(undone, revision=1) == before['session']['document']
    invoke(restarted, fresh, **args)  # receipt replay cannot reapply after Undo
    assert checkpoint(fresh, identity)['session']['document'] == undone
    assert project_bytes(tmp_path) == files


@pytest.mark.parametrize('change', [dict(selected_id='reference', reference_id='decor'),
                                  dict(finding_index=1), dict(safety_request={})])
def test_same_request_changed_body_conflicts_without_replacing_draft(tmp_path, change):
    agent, ports, identity = scene(tmp_path)
    result = invoke(agent, ports, **repair_args(identity))
    before = ports['modeling_drafts'].load(result['draft_id'])
    answer = call(agent, ports, **dict(repair_args(identity), **change))
    assert answer['kind'] == 'conflict'
    assert ports['modeling_drafts'].load(result['draft_id']) == before


@pytest.mark.parametrize('mode', ['edit', 'undo', 'reopen', 'digest'])
def test_outstanding_repair_cannot_cross_stale_undo_reopen_or_corrupt_digest(tmp_path, mode):
    agent, ports, identity = scene(tmp_path)
    prepared = invoke(agent, ports, **repair_args(identity))
    if mode == 'digest':
        drafts = ports['modeling_drafts']
        old = drafts.load(prepared['draft_id'])
        corrupt = deepcopy(old)
        corrupt['checkpoint']['base_digest'] = '0' * 64
        with ports['modeling_store'].locked():
            drafts.save(prepared['draft_id'], ports['modeling_store'].digest(old), corrupt)
    else:
        args = dict(action={'edit': 'batch', 'undo': 'undo', 'reopen': 'reopen'}[mode],
                    identity=identity, expected_revision=1, request_id='intervening')
        if mode == 'edit':
            args['operations'] = [dict(op='rename', name='Later edit')]
        invoke(agent, ports, **args)
    before = checkpoint(ports, identity)
    answer = call(agent, ports, action='draft_accept', identity=identity,
                  expected_revision=1 if mode in ('digest', 'reopen') else 2,
                  request_id='accept', draft_id=prepared['draft_id'])
    assert answer['kind'] == 'conflict'
    assert checkpoint(ports, identity) == before


@pytest.mark.parametrize('selected,reference,index,reason', [
    ('reference', 'decor', 0, 'selection_must_be_smaller'),
    ('decor', 'decor', 0, 'explicit_distinct_selection_required'),
    ('untouched', 'reference', 0, 'selection_not_addressed'),
    ('decor', 'reference', 9999, 'invalid_evidence')])
def test_unavailable_repair_has_structured_reason_and_no_draft(tmp_path, selected, reference, index, reason):
    agent, ports, identity = scene(tmp_path)
    before = checkpoint(ports, identity)
    args = dict(repair_args(identity), selected_id=selected, reference_id=reference, finding_index=index)
    answer = call(agent, ports, **args)
    assert answer['kind'] == 'unavailable' and answer['details']['reason'] == reason
    assert ports['modeling_drafts'].ids() == [] and checkpoint(ports, identity) == before


def test_locked_part_and_quota_refuse_without_taking_over_other_drafts(tmp_path):
    agent, ports, identity = scene(tmp_path, locked=True)
    answer = call(agent, ports, **repair_args(identity))
    assert answer['kind'] == 'unavailable'
    assert answer['details']['reason'] == 'selected_part_unavailable'
    invoke(agent, ports, action='batch', identity=identity, expected_revision=1,
           request_id='unlock', operations=[dict(op='set', id='decor', changes=dict(locked=False))])
    first = invoke(agent, ports, **dict(repair_args(identity), expected_revision=2))
    second = invoke(agent, ports, **dict(repair_args(identity), expected_revision=2, request_id='second'))
    old = {id: ports['modeling_drafts'].load(id) for id in ports['modeling_drafts'].ids()}
    answer = call(agent, ports, **dict(repair_args(identity), expected_revision=2, request_id='third'))
    assert answer['kind'] == 'unavailable' and answer['details']['reason'] == 'active_draft_quota'
    assert {id: ports['modeling_drafts'].load(id) for id in old} == old
    invoke(agent, ports, action='draft_reject', identity=identity, expected_revision=2,
           request_id='reject', draft_id=second['draft_id'])
    assert invoke(agent, ports, **dict(repair_args(identity), expected_revision=2,
                                     request_id='third'))['draft_id'] != first['draft_id']


def test_interrupted_accept_replays_core_receipt_without_second_history_entry(tmp_path, monkeypatch):
    agent, ports, identity = scene(tmp_path)
    prepared = invoke(agent, ports, **repair_args(identity))
    original = ports['modeling_drafts'].save
    def interrupted(*_args):
        raise OSError('injected decision checkpoint interruption')
    monkeypatch.setattr(ports['modeling_drafts'], 'save', interrupted)
    args = dict(action='draft_accept', identity=identity, expected_revision=1,
                request_id='accept', draft_id=prepared['draft_id'])
    assert call(agent, ports, **args)['kind'] == 'internal'
    after = checkpoint(ports, identity)
    assert after['session']['document']['revision'] == 2
    monkeypatch.setattr(ports['modeling_drafts'], 'save', original)
    result = invoke(agent, ports, **args)
    assert result['state'] == 'ACCEPTED'
    assert checkpoint(ports, identity) == after


def test_safety_corpus_router_uses_real_public_port_and_reports_failures(tmp_path):
    import json
    from tools.modeling_safety_replay import replay
    from tools.snapshot_diff import describe, run_corpus, selected_folders
    folder = Path('fixtures/corpus/modeling/safety')
    assert selected_folders([folder], 'modeling.safety') == [folder]
    assert run_corpus({}, folder, {'modeling_workspace'}) == (0, 0, [])
    count, passed, failures = replay(folder, describe)
    assert count == passed == 4 and failures == []
    (tmp_path/'cases.json').write_text(json.dumps([dict(id='deliberate_failure', operations=[
        dict(op='add', id='box', type='box')], qualification='unsafe', document_valid=True,
        coverage_complete=False)]), encoding='utf-8')
    count, passed, failures = replay(tmp_path, describe)
    assert count == 1 and passed == 0 and failures


def test_binding_includes_full_budgets_and_unsupported_repair_never_stores(tmp_path):
    agent, ports, identity = scene(tmp_path)
    base = invoke(agent, ports, **report_args(identity))
    custom = {'budgets': {'max_findings': 1}}
    limited = invoke(agent, ports, **report_args(identity, safety_request=custom))
    assert base['source_digest'] == limited['source_digest']
    assert base['request_digest'] != limited['request_digest']
    prepared = invoke(agent, ports, **repair_args(identity, safety_request=custom))
    payload = ports['modeling_drafts'].load(prepared['draft_id'])
    assert payload['safety']['request_digest'] == limited['request_digest']
    assert payload['create']['safety_request'] == custom
    before = checkpoint(ports, identity)
    for safety_request in ({'profile': 'unsupported'}, {'budgets': {'max_triangles': 0}},
                           {'budgets': {'unknown': 1}}, {'motions': [{}, {}]}):
        answer = call(agent, ports, **dict(repair_args(identity), request_id='unavailable',
                                           safety_request=safety_request))
        assert answer['kind'] == 'unavailable'
    assert ports['modeling_drafts'].ids() == [prepared['draft_id']]
    assert checkpoint(ports, identity) == before


def test_static_candidate_with_unsupported_motion_never_becomes_a_guarantee(tmp_path):
    agent, ports, identity = scene(tmp_path, hinge=True)
    motion = dict(group='hinge', axis='z', min_deg=0, max_deg=90)
    prepared = invoke(agent, ports, **repair_args(identity, safety_request={'motions': [motion]}))
    # The pure owner prioritizes an actual static unsafe finding before motion
    # coverage. A static candidate is not proof of that requested motion.
    assert prepared['before_report']['qualification'] == 'unsafe'
    assert prepared['candidate_report']['qualification'] == 'unverified'
    assert prepared['candidate_report']['renderer_evidence'] == 'not_attested'
    metadata = ports['modeling_drafts'].load(prepared['draft_id'])['safety']
    assert metadata['proposal']['guarantee'] == 'candidate_only_not_a_qualified_repair'
    assert prepared['renderer_qualification'] == 'unverified'


def test_real_ai_drafts_share_quota_cannot_be_taken_over_or_read_safety_metadata(tmp_path):
    from tests.py.integration.test_modeling_ai import approved_scope, call as ai_call
    agent, ports, identity = scene(tmp_path)
    authority = ports['modeling_ai_authority']
    for id in ('ai_first', 'ai_second'):
        scope = approved_scope(agent, ports, identity, ids=['decor'], revision=1, draft_id=id)
        ai_call(agent, authority, 'modeling_ai', dict(command='draft_create', identity=identity,
                draft_id=id, expected_revision=1, request_id=id), scope)
    old = {id: ports['modeling_drafts'].load(id) for id in ports['modeling_drafts'].ids()}
    assert call(agent, ports, **repair_args(identity))['details']['reason'] == 'active_draft_quota'
    assert {id: ports['modeling_drafts'].load(id) for id in old} == old
    invoke(agent, ports, action='draft_reject', identity=identity, expected_revision=1,
           request_id='reject-ai', draft_id='ai_first')
    prepared = invoke(agent, ports, **repair_args(identity))
    scope = approved_scope(agent, ports, identity, ids=['decor'], revision=1, draft_id=prepared['draft_id'])
    payload = ports['modeling_drafts'].load(prepared['draft_id'])
    with authority.approve(scope), authority.grant(identity['chat_id']):
        for command, extra in [('draft_create', {'expected_revision': 1}), ('draft_read', {'query': {}})]:
            answer = agent.call('modeling_ai', dict(command=command, identity=identity,
                draft_id=prepared['draft_id'], request_id='takeover', **extra))
            assert answer['kind'] in ('conflict', 'denied')
    assert ports['modeling_drafts'].load(prepared['draft_id']) == payload
    assert ports['modeling_drafts'].load('ai_second') == old['ai_second']


def test_existing_ai_id_collision_is_never_overwritten(tmp_path):
    from tests.py.integration.test_modeling_ai import approved_scope, call as ai_call
    agent, ports, identity = scene(tmp_path)
    draft_id = 'repair_'+ports['modeling_store'].digest(dict(identity=identity, request_id='repair'))[:40]
    scope = approved_scope(agent, ports, identity, ids=['decor'], revision=1, draft_id=draft_id)
    ai_call(agent, ports['modeling_ai_authority'], 'modeling_ai', dict(command='draft_create', identity=identity,
            draft_id=draft_id, expected_revision=1, request_id='ai-create'), scope)
    before = ports['modeling_drafts'].load(draft_id)
    assert call(agent, ports, **repair_args(identity))['kind'] == 'conflict'
    assert ports['modeling_drafts'].load(draft_id) == before


def test_prunes_only_old_completed_drafts_before_preparing_new_one(tmp_path):
    agent, ports, identity = scene(tmp_path)
    completed = invoke(agent, ports, **repair_args(identity))['draft_id']
    invoke(agent, ports, action='draft_reject', identity=identity, expected_revision=1,
           request_id='reject', draft_id=completed)
    drafts, store = ports['modeling_drafts'], ports['modeling_store']
    old = drafts.load(completed)
    with store.locked():
        drafts.save(completed, store.digest(old), dict(old, updated_at=0))
    active = invoke(agent, ports, **dict(repair_args(identity), request_id='active'))['draft_id']
    assert drafts.load(completed) is None
    before = drafts.load(active)
    invoke(agent, ports, **dict(repair_args(identity), request_id='next'))
    assert drafts.load(active) == before


@pytest.mark.parametrize('field', ['source', 'request', 'candidate', 'scope', 'operations',
                                 'creation', 'preview', 'selection', 'renderer'])
def test_stored_repair_binding_and_ordinary_operation_scope_fail_closed(tmp_path, field):
    agent, ports, identity = scene(tmp_path)
    prepared = invoke(agent, ports, **repair_args(identity))
    drafts, store, core = ports['modeling_drafts'], ports['modeling_store'], ports['modeling_core']
    old = drafts.load(prepared['draft_id'])
    corrupt = deepcopy(old)
    if field == 'source':
        corrupt['safety']['source_digest'] = '0'*64
    elif field == 'request':
        corrupt['safety']['safety_request']['budgets']['max_pairs'] = 0
    elif field == 'candidate':
        corrupt['safety']['candidate_digest'] = '0'*64
    elif field == 'creation':
        corrupt['create']['finding_index'] = 1
    elif field == 'preview':
        corrupt['prepared_result']['renderer_qualification'] = 'qualified'
    elif field == 'selection':
        corrupt['safety']['proposal']['reference'] = 'untouched'
    elif field == 'renderer':
        corrupt['safety']['before_report']['renderer_evidence'] = 'attested'
    elif field == 'scope':
        document = corrupt['checkpoint']['document']
        next(e for e in document['elements'] if e['id'] == 'reference')['position'][0] = .5
        digest = sha256(core.serialize(document)).hexdigest()
        corrupt['safety']['candidate_digest'] = digest
        corrupt['safety']['candidate_report']['source_digest'] = digest
    else:
        corrupt['safety']['proposal']['operations'][0]['ids'] = ['reference']
    with store.locked():
        drafts.save(prepared['draft_id'], store.digest(old), corrupt)
    before = checkpoint(ports, identity)
    for action in ('draft_state', 'draft_accept'):
        args = dict(action=action, identity=identity, draft_id=prepared['draft_id'])
        if action == 'draft_accept':
            args.update(expected_revision=1, request_id='accept')
        assert call(agent, ports, **args)['kind'] == 'conflict'
    assert checkpoint(ports, identity) == before
