"""Transfer cannot grant a scope, target another draft or change protected RGBA."""
import copy
import json
from tests.py.integration.test_graphics_ai import drawing, call
from tests.py.integration.test_graphics_region_readback import flats
from tests.py.integration.test_graphics_region_transfer import operation


def test_transfer_without_authority_or_with_foreign_context_is_denied_atomically(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        for context, draft in [(dict(identity, chat_id='foreign'), 'draft_test'), (identity, 'foreign-draft')]:
            error = agent.call('graphics_ai', dict(command='draft_batch', identity=context, draft_id=draft,
                request_id='foreign-transfer', expected_revision=3, operations=[operation()]))
            assert not error['ok'] and 'result' not in error
            assert ports['graphics_drafts'].load('draft_test') == before
            assert ports['graphics_store'].load(identity['document_id']) == working
    error = call(agent, identity, 'draft_batch', 'expired-transfer', expected_revision=3, operations=[operation()], ok=False)
    assert 'result' not in error and ports['graphics_drafts'].load('draft_test') == before


def test_transfer_extra_fields_and_unknown_roles_never_echo_values_or_change_state(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        flats(agent, identity)
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        for number, op in enumerate([dict(operation(), from_role='PRIVATE_VALUE_DO_NOT_ECHO'),
                                     dict(operation(), layer='PRIVATE_VALUE_DO_NOT_ECHO'),
                                     dict(operation(), to_role={'PRIVATE_VALUE_DO_NOT_ECHO': True})]):
            error = call(agent, identity, 'draft_batch', 'malformed-'+str(number), expected_revision=3,
                         operations=[op], ok=False)
            assert error['kind'] == 'invalid_input' and 'PRIVATE_VALUE' not in json.dumps(error)
            assert ports['graphics_drafts'].load('draft_test') == before
