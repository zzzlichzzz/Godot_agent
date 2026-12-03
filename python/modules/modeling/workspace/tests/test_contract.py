"""The public tool cannot confer native manual authority on itself."""
import pytest
from python.kernel.errors import AppError
from python.modules.modeling.workspace.app import call
from python.modules.modeling.workspace.tools import TOOLS


class Refusal:
    def require(self):
        raise AppError('unavailable','No native manual scope')


class Context:
    def port(self, name):
        assert name=='modeling_manual'
        return Refusal()


@pytest.mark.parametrize('action',['list','new','state','read','meshes','batch','undo','redo','close','reopen'])
def test_every_action_requires_authority_before_state_access(action):
    with pytest.raises(AppError) as error:
        call('modeling_workspace',dict(action=action,confirmed=True),Context())
    assert error.value.kind=='unavailable'


def test_mutation_contract_does_not_claim_game_write_approval():
    tool=TOOLS[0]
    assert tool.effects=='write'
    assert tool.requires_preview is False
    assert tool.availability=='editor'
