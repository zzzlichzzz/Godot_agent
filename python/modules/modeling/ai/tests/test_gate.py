import pytest
from python.kernel.errors import AppError
from python.modules.modeling.ai.app import call


def test_absent_provider_scope_is_typed_unavailable():
    class Missing:
        def port(self,_):raise AppError('unavailable','No editor authority')
    with pytest.raises(AppError) as caught:
        call('modeling_ai',dict(identity={'chat_id':'c'}),Missing())
    assert caught.value.kind=='unavailable'
