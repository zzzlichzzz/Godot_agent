"""Private platform binding must not disable independent tools or alter pins."""
from python.runtime.bootstrap import default_ports, build_agent


def project_at(tmp_path):
    root=tmp_path/'project'
    root.mkdir()
    (root/'project.godot').write_text('config_version=5\n',encoding='utf-8')
    return root


def test_failed_modeling_platform_isolated_from_core_and_other_tools(tmp_path,monkeypatch):
    import python.runtime.modeling_bindings as bindings
    def broken(*args):
        raise OSError('private adapter unavailable')
    monkeypatch.setattr(bindings,'ModelingStore',broken)
    root=project_at(tmp_path)
    ports=default_ports(str(root),'test',state_dir=str(tmp_path/'state'))
    agent=build_agent(project_root=str(root),profile='test',ports=ports)
    assert 'modeling.workspace' in agent.disabled()
    assert 'modeling.editor' not in agent.disabled()
    assert 'modeling_manual' not in ports and 'modeling_store' not in ports
    assert ports['modeling_core'].new('m')['model_id']=='m'
    assert any(t['name']=='read' for t in agent.tools())


def test_disabled_workspace_does_not_construct_private_adapters(tmp_path,monkeypatch):
    import python.runtime.modeling_bindings as bindings
    constructed=[]
    def forbidden(*args):
        constructed.append(True)
        raise AssertionError('disabled owner constructed an adapter')
    monkeypatch.setattr(bindings,'ModelingStore',forbidden)
    monkeypatch.setenv('GODOT_AGENT_DISABLED_MODULES','modeling.workspace')
    root=project_at(tmp_path)
    ports=default_ports(str(root),'test',state_dir=str(tmp_path/'state'))
    assert 'modeling_manual' not in ports and 'modeling_store' not in ports
    assert 'modeling_core' in ports
    assert constructed==[]


def test_missing_modeling_platform_binding_is_isolated(tmp_path,monkeypatch):
    import builtins
    original=builtins.__import__
    def unavailable(name,*args,**kwargs):
        if name=='python.runtime.modeling_bindings':
            raise ImportError('modeling platform missing')
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,'__import__',unavailable)
    root=project_at(tmp_path)
    ports=default_ports(str(root),'test',state_dir=str(tmp_path/'state'))
    agent=build_agent(project_root=str(root),profile='test',ports=ports)
    assert 'modeling.workspace' in agent.disabled()
    assert 'modeling.editor' not in agent.disabled()
    assert any(t['name']=='read' for t in agent.tools())
