"""Each actual source entry holds its installation lease around startup and work."""
import io

import pytest

from python.runtime.installation import runtime_lease
from python.substrate.deployment.installation import lease
from python.runtime.exe_binding import policy_agent_dir
from pathlib import Path


@pytest.mark.parametrize('channel', ['http', 'mcp', 'cli'])
@pytest.mark.parametrize('failure', [ValueError, BlockingIOError])
def test_entry_lease_covers_startup_and_releases_after_error(monkeypatch, tmp_path, channel, failure):
    addon = policy_agent_dir(Path(__file__).resolve().parents[3])
    project = tmp_path / 'project'
    state = tmp_path / 'external-state'
    project.mkdir()
    state.mkdir()
    observed = []

    def startup(*_args, **_kwargs):
        with pytest.raises(BlockingIOError):
            with lease(addon, exclusive=True):
                pytest.fail('Runtime did not hold the installation lease')
        observed.append(channel)
        raise failure('test-owned startup refusal')

    if channel == 'http':
        from python.channels.http import app
        monkeypatch.setattr(app, 'configure_chrome_env', startup)
        with pytest.raises(failure, match='test-owned'):
            app.serve(tmp_path / 'project', tmp_path / 'state')
    elif channel == 'mcp':
        from python.channels.mcp import stdio
        from python.runtime import bootstrap
        monkeypatch.setattr(bootstrap, 'default_ports', startup)
        with pytest.raises(SystemExit) as error:
            stdio.main(['--project', str(project), '--state', str(state)])
        assert error.value.code == 2
    else:
        from python.channels.cli.main import main
        with pytest.raises(failure, match='test-owned'):
            main(['--project', str(project), 'tools', 'list'],
                 agent_factory=startup, stdin=io.StringIO(), stdout=io.StringIO())
    assert observed == [channel]
    with lease(addon, exclusive=True):
        with pytest.raises(BlockingIOError):
            with runtime_lease():
                pytest.fail('New runtime started during installation')
