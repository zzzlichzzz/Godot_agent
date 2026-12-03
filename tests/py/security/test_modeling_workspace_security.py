import pytest
from tests.py.integration.test_modeling_workspace import assembled, new


@pytest.mark.parametrize('extra',[{}, {'manual':True}, {'confirmed':True}, {'origin':'native'}, {'tool':'modeling_workspace'}])
def test_provider_or_mcp_arguments_cannot_mint_manual_authority(tmp_path,extra):
    agent, ports = assembled(tmp_path)
    answer = agent.call('modeling_workspace',dict(action='list',**extra))
    assert not answer['ok']
    assert ports['modeling_store'].ids()==[]


def test_foreign_project_chat_and_session_are_rejected_without_writes(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = new(agent,ports)['identity']
    store = ports['modeling_store']
    before = store.load(identity['model_id'])
    for field in ('project_id','chat_id','session_id','model_id'):
        with ports['modeling_manual'].grant():
            answer = agent.call('modeling_workspace',dict(action='batch',identity=dict(identity,**{field:'foreign'}),
                expected_revision=0,request_id='attack',operations=[dict(op='rename',name='No')]))
        assert answer['kind'] in ('conflict','not_found')
        assert store.load(identity['model_id'])==before


def test_manual_scope_resets_after_exception(tmp_path):
    agent, ports = assembled(tmp_path)
    with pytest.raises(RuntimeError):
        with ports['modeling_manual'].grant():
            raise RuntimeError('cancelled route')
    assert agent.call('modeling_workspace',dict(action='list'))['kind']=='unavailable'


@pytest.mark.parametrize('bad',['../outside','C:/outside','res://outside','https://example.org','a/b'])
def test_checkpoint_keys_are_not_paths(tmp_path,bad):
    agent, ports = assembled(tmp_path)
    with pytest.raises(Exception) as error:
        ports['modeling_store'].load(bad)
    assert getattr(error.value,'kind',None)=='invalid_input'


def test_physical_project_identity_never_folds_distinct_case(monkeypatch):
    import python.substrate.editor.modeling_manual as manual
    import python.substrate.fs.modeling_identity as identity
    from python.substrate.store.modeling_store import ModelingStore
    class PhysicalPath:
        def __init__(self,value): self.value=value
        def resolve(self): return self
        def as_posix(self): return self.value
    # A resolved physical path may differ only in case on Windows too.
    # The resolver owns alias handling; transport must not merge its identities.
    monkeypatch.setattr(identity,'Path',PhysicalPath)
    upper=manual.ModelingManual('C:/case-sensitive/Project')
    lower=manual.ModelingManual('C:/case-sensitive/project')
    assert upper.project_header!=lower.project_header
    assert not upper.matches_project(lower.project_header)
    a=ModelingStore('unused-state','C:/case-sensitive/Project')
    b=ModelingStore('unused-state','C:/case-sensitive/project')
    assert a.project_id!=b.project_id and a.root!=b.root
