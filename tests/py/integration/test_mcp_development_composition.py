"""Release lifetime/context semantics enclose optional development MCP bridges."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from python.channels.mcp import stdio
from python.runtime import bootstrap, mcp_services
from python.runtime.exe_binding import policy_agent_dir
from python.substrate.deployment.installation import lease


@pytest.mark.parametrize('broken_pipe', [False, True])
def test_local_editor_profile_and_optional_bridges_share_the_runtime_lease(monkeypatch, tmp_path, broken_pipe):
    addon = policy_agent_dir(Path(__file__).resolve().parents[3])
    project, state = tmp_path/'project', tmp_path/'state'
    project.mkdir()
    ports, agent, closed = {}, object(), []
    bridges = {name: SimpleNamespace(close=lambda name=name: closed.append(name))
               for name in ('modeling', 'graphics', 'animation')}

    def locked():
        with pytest.raises(BlockingIOError):
            with lease(addon, exclusive=True):
                pytest.fail('The release installation lease must cover the entire MCP lifetime')

    def default_ports(root, *, profile, state_dir, local_editor):
        locked()
        assert Path(root) == project and Path(state_dir) == state
        assert profile == 'cli' and local_editor is True
        return ports

    def build(root, *, profile, ports, local_editor):
        locked()
        assert Path(root) == project and profile == 'cli' and local_editor is True
        return agent

    def serve(actual, **bound):
        locked()
        assert actual is agent and bound == bridges
        if broken_pipe:
            raise BrokenPipeError()

    monkeypatch.setattr(bootstrap, 'default_ports', default_ports)
    monkeypatch.setattr(bootstrap, 'build_agent', build)
    monkeypatch.setattr(stdio, 'serve_stdio', serve)
    for name, bridge in bridges.items():
        monkeypatch.setattr(mcp_services, name+'_bridge', lambda actual, bound, bridge=bridge:
                            bridge if actual is agent and bound is ports else None)
    assert stdio.main(['--project', str(project), '--state', str(state)]) == 0
    assert closed == list(bridges)
    with lease(addon, exclusive=True):
        pass
