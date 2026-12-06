"""G003-A001 F01: command-specific fields must be discoverable and actionable."""
import copy
import json
import os
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor import ai
from python.modules.graphics.editor.skill import call as skill
from python.runtime.bootstrap import build_agent, default_ports
from tests.py.integration.test_graphics_ai import drawing, call, PLAN
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_graphics_stdio import Stdio

COMMON = {'command', 'identity', 'draft_id', 'request_id'}
FIELDS = dict(draft_create={'plan'}, draft_read=set(), draft_diagnostics=set(),
              draft_preview={'query'}, draft_batch={'expected_revision', 'operations'},
              draft_advance={'expected_revision'}, draft_back={'expected_revision'},
              draft_offer={'expected_revision'}, draft_reject=set())
OPTIONAL = dict(draft_read={'query'}, draft_batch={'query'})


class NoAuthorityAccess:
    def port(self, name):
        raise AssertionError('Malformed requests must not look up authority or private state.')


@pytest.mark.parametrize('command', sorted(FIELDS))
def test_each_command_reports_its_exact_required_missing_and_unexpected_fields(command):
    args = dict(command=command, identity={}, draft_id='example', request_id='example')
    args['query' if command not in ('draft_preview', 'draft_read') else 'expected_revision'] = 'PRIVATE_VALUE_NOT_TO_ECHO'
    extra = set(args) - (COMMON | FIELDS[command] | OPTIONAL.get(command, set()))
    missing = (COMMON | FIELDS[command]) - set(args)
    with pytest.raises(AppError) as caught:
        ai.execute(args, NoAuthorityAccess())
    error = caught.value
    assert error.kind == 'invalid_input' and error.hint
    assert error.details == dict(reason='graphics_command_fields', command=command,
        required_fields=sorted(COMMON | FIELDS[command]), missing_fields=sorted(missing),
        optional_fields=sorted(OPTIONAL.get(command, set())),
        unexpected_fields=sorted(extra), unexpected_field_count=len(extra), draft_unchanged=True)
    assert 'PRIVATE_VALUE_NOT_TO_ECHO' not in json.dumps(error.payload())


@pytest.mark.parametrize('args', [None, [], {}, {'command': []}, {'command': {}},
                                  {'command': True}, {'command': 'untrusted-command-value'}])
def test_malformed_command_has_safe_recovery_without_private_state_or_type_error(args):
    with pytest.raises(AppError) as caught:
        ai.execute(args, NoAuthorityAccess())
    assert caught.value.kind == 'invalid_input' and caught.value.hint
    assert caught.value.details['commands'] == sorted(FIELDS)
    assert 'untrusted-command-value' not in json.dumps(caught.value.payload())


def test_arbitrary_unexpected_names_and_values_are_not_echoed_in_diagnostics():
    args = dict(command='draft_read', identity={}, draft_id='example', request_id='example')
    args.update({f'PRIVATE_UNKNOWN_NAME_{n}': 'PRIVATE_SECRET' for n in range(128)})
    with pytest.raises(AppError) as caught:
        ai.execute(args, NoAuthorityAccess())
    details = caught.value.details
    assert details['unexpected_fields'] == ['<unrecognized>']
    assert details['unexpected_field_count'] == 128
    assert 'PRIVATE_' not in json.dumps(caught.value.payload())


def test_read_only_discovery_returns_detached_exact_command_fields_and_honest_scope():
    found = skill(dict(command='discover'))
    expected = {name:dict(required_fields=sorted(COMMON | extras),
                          revision_required='expected_revision' in extras,
                          optional_fields=sorted(OPTIONAL.get(name, set())))
                for name, extras in FIELDS.items()}
    assert found['command_fields'] == expected
    found['command_fields']['draft_preview']['required_fields'].append('invented')
    assert skill(dict(command='discover'))['command_fields'] == expected
    text = skill(dict(command='load', section='tools'))['content']
    assert 'command_fields' in text and 'unexpected_fields' in text
    assert 'draft_preview' in text and 'not expected_revision' in text
    assert 'not a complete nested JSON schema' in text


def test_preview_extra_revision_is_refused_atomically_then_recovers_without_repainting(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        created = call(agent, identity, 'draft_create', 'create', plan=PLAN)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        query = dict(x=0, y=0, width=4, height=4)
        refused = call(agent, identity, 'draft_preview', 'bad-preview', ok=False,
                       query=query, expected_revision=created['revision'])
        assert refused['details']['unexpected_fields'] == ['expected_revision']
        assert refused['details']['missing_fields'] == [] and refused['details']['draft_unchanged']
        assert ports['graphics_drafts'].load('draft_test') == before
        assert ports['graphics_store'].load(identity['document_id']) == working
        corrected = call(agent, identity, 'draft_preview', 'corrected-preview', query=query)
        assert corrected['revision'] == created['revision']
        assert corrected['palette'] == [[0, 0, 0, 0]]
        assert ports['graphics_store'].load(identity['document_id']) == working


def run_stdio_feedback(tmp_path, executable=None):
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'cli', state_dir=str(tmp_path / 'state'))
    agent = build_agent(str(project), 'cli', ports=ports)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual',
                      name='Command feedback fixture', width=4, height=4)['identity']
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Command-field client', version='1'))
        resource = client.resource()
        def rpc(name, **arguments):
            response = client.rpc('tools/call', name=name, arguments=arguments)
            return response, json.loads(next(p['text'] for p in response['content'] if p['type'] == 'text'))
        response, discovered = rpc('graphics_skill', command='discover')
        assert not response.get('isError')
        assert discovered['result']['command_fields']['draft_preview']['revision_required'] is False
        response, denied = rpc('graphics_ai', command='draft_read', identity=identity,
                               draft_id='unapproved', request_id='read-unapproved')
        assert response['isError'] and denied['kind'] == 'unavailable'
        assert denied['message'] == 'Approve this MCP client separately in Graphics first.'
        assert client.resource()['consent'] == 'not_requested'
        assert not ports['graphics_store'].load(identity['document_id'])['dirty']
        prepared = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=0,
                          request_id='prepare', connection_id=resource['connection_id'])
        invoke(agent, ports, action='mcp_decision', identity=identity, connection_id=resource['connection_id'],
               ticket_id=prepared['scope']['ticket_id'], approved=True)
        scope = client.resource()['scope']
        base = dict(identity=identity, draft_id=scope['draft_id'])
        response, created = rpc('graphics_ai', **base, command='draft_create', request_id='create', plan=PLAN)
        assert not response.get('isError')
        before = copy.deepcopy(ports['graphics_drafts'].load(scope['draft_id']))
        query = dict(x=0, y=0, width=4, height=4)
        response, refused = rpc('graphics_ai', **base, command='draft_preview', request_id='bad-preview',
                                expected_revision=created['result']['revision'], query=query)
        assert response['isError'] and refused['kind'] == 'invalid_input' and refused['hint']
        assert refused['details']['unexpected_fields'] == ['expected_revision']
        assert refused['details']['required_fields'] == sorted(COMMON | {'query'})
        assert ports['graphics_drafts'].load(scope['draft_id']) == before
        response, corrected = rpc('graphics_ai', **base, command='draft_preview',
                                  request_id='corrected-preview', query=query)
        assert not response.get('isError') and any(p['type'] == 'image' for p in response['content'])
        assert corrected['result']['revision'] == created['result']['revision']
        response, rejected = rpc('graphics_ai', **base, command='draft_reject', request_id='reject')
        assert not response.get('isError') and rejected['result']['status'] == 'rejected'
        assert not ports['graphics_store'].load(identity['document_id'])['dirty']
    finally:
        client.close()


def test_public_source_mcp_exposes_fields_refuses_extra_preview_field_and_recovers(tmp_path):
    run_stdio_feedback(tmp_path)


@pytest.mark.needs_live
def test_public_packaged_mcp_command_feedback(tmp_path):
    executable = os.environ.get('GODOT_AGENT_TEST_SERVER_EXE')
    if not executable:
        pytest.skip('explicit packaged candidate required; a skip is not acceptance')
    run_stdio_feedback(tmp_path, executable)
