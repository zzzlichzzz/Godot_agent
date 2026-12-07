"""Cold MCP startup precedes the native budget handshake, with owned cleanup."""
import pytest

from tests.py.live import test_modeling_async_actions as fixture


@pytest.mark.parametrize('failure', [None, 'initialize', 'native'])
def test_budget_initializes_before_yield_and_closes_on_failure(tmp_path, monkeypatch, failure):
    calls = []

    class Client:
        def __init__(self, project, state, log, executable):
            assert project == tmp_path/'project' and (project/'project.godot').is_file()
            assert not (project/'fixture-ready.marker').exists()
            assert state == tmp_path/'state/rebuild_state'
            calls.append('start')

        def rpc(self, method, **params):
            assert method == 'initialize'
            calls.append(method)
            if failure == 'initialize':
                raise RuntimeError('startup failed')

        def close(self):
            calls.append('close')

    monkeypatch.setenv('GODOT_AGENT_TEST_SERVER_EXE', 'owned-test-executable')
    monkeypatch.setattr(fixture, 'Stdio', Client)

    def run():
        with fixture.prepared_budget_client(tmp_path, 'budget') as client:
            assert isinstance(client, Client)
            assert calls == ['start', 'initialize']
            calls.append('native')
            if failure == 'native':
                raise RuntimeError('native failed')

    if failure:
        with pytest.raises(RuntimeError):
            run()
    else:
        run()
    assert calls == ['start', 'initialize'] + ([] if failure == 'initialize' else ['native']) + ['close']


def test_nonbudget_actions_do_not_start_an_mcp_client(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail('Nonbudget actions must not start MCP')

    monkeypatch.setattr(fixture, 'Stdio', unexpected)
    with fixture.prepared_budget_client(tmp_path, 'whole_action') as client:
        assert client is None
    assert not (tmp_path/'project').exists()
