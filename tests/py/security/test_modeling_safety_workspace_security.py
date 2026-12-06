"""Safety reports/candidates cannot mint authority or attest the Godot renderer."""
from copy import deepcopy
import pytest
from tests.py.integration.test_modeling_safety_workspace import (
    call, checkpoint, project_bytes, repair_args, report_args, scene)
from tests.py.integration.test_modeling_workspace import invoke


@pytest.mark.parametrize('action', ['safety_report', 'safety_repair_prepare'])
def test_new_actions_require_real_native_authority_and_full_current_identity(tmp_path, action):
    agent, ports, identity = scene(tmp_path)
    args = report_args(identity) if action == 'safety_report' else repair_args(identity)
    before = checkpoint(ports, identity)
    assert agent.call('modeling_workspace', args)['kind'] == 'unavailable'
    for field in ('project_id', 'chat_id', 'session_id', 'model_id'):
        foreign = dict(identity, **{field: 'foreign'})
        answer = call(agent, ports, **dict(args, identity=foreign))
        assert answer['kind'] in ('conflict', 'not_found')
    assert call(agent, ports, **dict(args, expected_revision=0))['kind'] == 'stale_plan'
    assert checkpoint(ports, identity) == before and ports['modeling_drafts'].ids() == []


@pytest.mark.parametrize('safety_request', [None, [], 'profile', {'extra': True}, {'profile': []},
                                    {'motions': {}}, {'budgets': []}, {'renderer_evidence': 'attested'}])
@pytest.mark.parametrize('action', ['safety_report', 'safety_repair_prepare', 'publish_prepare'])
def test_strict_request_shape_and_unknown_fields_never_mutate(tmp_path, safety_request, action):
    agent, ports, identity = scene(tmp_path)
    if action == 'safety_report':
        args = report_args(identity)
    elif action == 'safety_repair_prepare':
        args = repair_args(identity)
    else:
        args = dict(action=action, identity=identity, expected_revision=1,
                    request_id='publish', path='res://model.gamodel.json')
    before, files = checkpoint(ports, identity), project_bytes(tmp_path)
    answer = call(agent, ports, **dict(args, safety_request=safety_request))
    assert answer['kind'] == 'invalid_input'
    assert checkpoint(ports, identity) == before and project_bytes(tmp_path) == files
    assert ports['modeling_drafts'].ids() == []


@pytest.mark.parametrize('field,value', [('report', {'renderer_evidence': 'attested'}),
                                       ('evidence', {'approved': True}), ('approved', True),
                                       ('operations', [dict(op='delete', ids=['reference'])]),
                                       ('ids', ['decor'])])
def test_repair_rejects_caller_evidence_operations_and_approval(tmp_path, field, value):
    agent, ports, identity = scene(tmp_path)
    before = checkpoint(ports, identity)
    answer = call(agent, ports, **dict(repair_args(identity), **{field: value}))
    assert answer['kind'] == 'invalid_input'
    assert checkpoint(ports, identity) == before and ports['modeling_drafts'].ids() == []


@pytest.mark.parametrize('separated,safety_request', [
    (True, {}), (False, {}), (True, {'profile': 'unsupported'}),
    (True, {'budgets': {'max_pairs': 0}})])
def test_opt_in_gate_blocks_even_conditional_qualified_before_serializers_and_plan_effects(
        tmp_path, monkeypatch, separated, safety_request):
    agent, ports, identity = scene(tmp_path, separated=separated)
    if separated and not safety_request:
        report = invoke(agent, ports, **report_args(identity))['report']
        assert report['qualification'] == 'qualified'
    before, files = checkpoint(ports, identity), project_bytes(tmp_path)
    called = []
    def forbidden(*_args, **_kwargs):
        called.append(True)
        raise AssertionError('blocked gate reached compiler/serializer/files.prepare')
    for name, method in [('modeling_compiler', 'compile'), ('modeling_compiler', 'groups'),
                         ('modeling_scene', 'serialize'), ('file_publication', 'prepare')]:
        monkeypatch.setattr(ports[name], method, forbidden)
    args = dict(action='publish_prepare', identity=identity, expected_revision=1,
                request_id='publish', path='res://models/safe.gamodel.json', safety_request=safety_request)
    answer = call(agent, ports, **args)
    assert answer['kind'] == 'unavailable', answer
    details = answer['details']
    assert details['reason'] in ('renderer_premises_not_attested', 'unsafe_geometry')
    assert details['renderer_qualification'] == 'unverified'
    assert details['report']['renderer_evidence'] == 'not_attested'
    assert details['identity'] == identity and details['revision'] == 1
    assert called == [] and checkpoint(ports, identity) == before
    assert project_bytes(tmp_path) == files
    assert call(agent, ports, **args) == answer


def test_client_and_source_attestation_cannot_open_export_gate(tmp_path):
    agent, ports, identity = scene(tmp_path, separated=True)
    args = dict(action='publish_prepare', identity=identity, expected_revision=1,
                request_id='publish', path='res://model.gamodel.json', safety_request={})
    for extra in ({'report': {'qualification': 'qualified', 'renderer_evidence': 'attested'}},
                  {'renderer_qualification': 'qualified'}, {'approved': True}):
        assert call(agent, ports, **dict(args, **extra))['kind'] == 'invalid_input'
    doc = deepcopy(checkpoint(ports, identity)['session']['document'])
    doc['renderer_evidence'] = 'attested'
    with pytest.raises(Exception) as error:
        ports['modeling_core'].validate(doc)
    assert getattr(error.value, 'kind', None) == 'invalid_input'
    assert call(agent, ports, **args)['kind'] == 'unavailable'


def test_no_new_safety_public_tool_or_ai_context_leak(tmp_path):
    agent, ports, identity = scene(tmp_path)
    assert not [tool for tool in agent.tools() if 'safety' in tool['name']]
    invoke(agent, ports, **report_args(identity))
    prepared = invoke(agent, ports, **repair_args(identity))
    context = invoke(agent, ports, action='ai_context', identity=identity, expected_revision=1,
                     ids=['decor'], fields=['id'])
    assert not {'safety', 'safety_report', 'report', 'renderer_evidence'} & context.keys()
    answer = agent.call('modeling_ai', dict(command='draft_read', identity=identity,
        draft_id=prepared['draft_id'], request_id='read', query={}))
    assert answer['kind'] == 'unavailable'


def test_absent_safety_request_preserves_normal_and_static_publication(tmp_path, monkeypatch):
    agent, ports, identity = scene(tmp_path, separated=True)
    monkeypatch.setattr(ports['modeling_scene'], 'serialize', lambda _spec: b'[gd_scene format=3]\n')
    invoke(agent, ports, action='batch', identity=identity, expected_revision=1, request_id='group',
           operations=[dict(op='add', id='static', type='group'),
                       dict(op='reparent', ids=['decor', 'reference'], parent='static')])
    def forbidden(*_args, **_kwargs):
        raise AssertionError('legacy publication must not invoke safety')
    monkeypatch.setattr(ports['modeling_safety'], 'qualify', forbidden)
    for groups, request in [([], 'normal'), (['static'], 'static')]:
        args = dict(action='publish_prepare', identity=identity, expected_revision=2,
                    request_id=request, path='res://'+request+'.gamodel.json', merge_groups=groups)
        plan = invoke(agent, ports, **args)
        assert invoke(agent, ports, **args) == plan
        assert 'safety_request' not in plan
        owner = checkpoint(ports, identity)['publications'][plan['plan_id']]['owner']
        assert 'safety_request' not in owner


@pytest.mark.parametrize('location', ['plan', 'owner'])
def test_safety_bearing_stored_plan_cannot_be_downgraded_by_replay_or_confirm(tmp_path, monkeypatch, location):
    agent, ports, identity = scene(tmp_path, separated=True)
    monkeypatch.setattr(ports['modeling_scene'], 'serialize', lambda _spec: b'[gd_scene format=3]\n')
    args = dict(action='publish_prepare', identity=identity, expected_revision=1,
                request_id='publish', path='res://normal.gamodel.json')
    prepared = invoke(agent, ports, **args)
    store = ports['modeling_store']
    old = checkpoint(ports, identity)
    corrupt = deepcopy(old)
    plan = corrupt['publications'][prepared['plan_id']]
    (plan if location == 'plan' else plan['owner'])['safety_request'] = {}
    with store.locked():
        store.save(identity['model_id'], store.digest(old), corrupt)
    def forbidden(*_args, **_kwargs):
        raise AssertionError('gated plan reached confirmation')
    monkeypatch.setattr(ports['file_publication'], 'confirm', forbidden)
    monkeypatch.setattr(ports['modeling_compiler'], 'groups', forbidden)
    monkeypatch.setattr(ports['modeling_scene'], 'serialize', forbidden)
    before, files = checkpoint(ports, identity), project_bytes(tmp_path)
    assert call(agent, ports, **args)['kind'] == 'unavailable'
    confirm = dict(action='publish_confirm', identity=identity, expected_revision=1,
                   request_id='confirm', plan_id=prepared['plan_id'], digest=prepared['digest'], approved=True)
    assert call(agent, ports, **confirm)['kind'] == 'unavailable'
    if location == 'plan':
        listed = invoke(agent, ports, action='publish_list', identity=identity)['items'][0]
        assert listed['confirmation_available'] is False
        assert listed['reprepare']['safety_request'] == {}
    assert checkpoint(ports, identity) == before and project_bytes(tmp_path) == files
