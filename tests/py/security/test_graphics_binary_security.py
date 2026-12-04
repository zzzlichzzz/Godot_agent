"""SEC-GRAPHICS1: graphics data cannot acquire authority or evade existing file WAL."""
import pytest
from tests.py.integration.test_modeling_workspace import assembled
from tests.py.integration.test_graphics_publication import invoke, prepare
from python.modules.editing.shared.script_edits import apply_step
from python.kernel.errors import AppError


def test_invalid_png_is_input_error_without_state_or_project_mutation(tmp_path):
    agent, ports = assembled(tmp_path)
    project = tmp_path/'project'
    (project/'bad.png').write_bytes(b'not a PNG')
    before = {p.name: p.read_bytes() for p in project.iterdir()}
    with ports['graphics_manual'].grant():
        result = agent.call('graphics_workspace', dict(action='import_png', request_id='bad', chat_id='manual', path='res://bad.png'))
    assert not result['ok'] and result['kind'] == 'invalid_input'
    assert ports['graphics_store'].ids() == []
    assert {p.name: p.read_bytes() for p in project.iterdir()} == before


def test_prepared_binary_plan_cannot_cross_identity_or_digest(tmp_path):
    agent, ports, identity, plan = prepare(tmp_path)
    other = invoke(agent, ports, action='new', request_id='other', chat_id='manual', name='Other', width=1, height=1)
    for foreign, digest in [(other['identity'], plan['digest']), (identity, '0'*64)]:
        with ports['graphics_manual'].grant():
            result = agent.call('graphics_workspace', dict(action='publish_confirm', identity=foreign,
                expected_revision=0 if foreign != identity else 1, request_id='confirm',
                plan_id=plan['plan_id'], digest=digest, approved=True))
        assert not result['ok'] and result['kind'] == 'conflict'
    assert not (tmp_path/'project/art').exists()


@pytest.mark.parametrize('payload', [{'bytes_b64':'!'}, {'bytes_b64':'AA==','text':'x'}, {'bytes_b64':False}])
def test_binary_create_rejects_ambiguous_or_malformed_payload(payload):
    with pytest.raises(AppError):
        apply_step(None, dict(op='create', target='res://image.png', expected_hash='', payload=payload))
