"""Diagnostics must be the only section of a direct request, including with two opt-ins."""
import pytest

from python.kernel.errors import AppError
from python.runtime.bootstrap import build_agent
from python.substrate.editor.local_context import LocalEditorContext


@pytest.mark.parametrize('outer', [None, ['tools'], ['runtime'], ['tools', 'diagnostics'], [' diagnostics ']])
def test_other_context_request_cannot_lend_diagnostic_permission(tmp_path, monkeypatch, outer):
    monkeypatch.setenv('GODOT_AGENT_MCP_DIAGNOSTICS', '1')
    port = LocalEditorContext(tmp_path / 'project', tmp_path / 'state')
    monkeypatch.setattr(port, '_mailbox', lambda: pytest.fail('unexpected exchange'))
    with port.direct_request(outer), pytest.raises(AppError) as error:
        port.snapshot('diagnostics')
    assert error.value.details == {'reason': 'no_module'}


@pytest.mark.parametrize('names', [['tools', 'diagnostics'], ['diagnostics', 'editor'], [' diagnostics '],
                                   ['diagnostics', 'diagnostics'], ['runtime', 'diagnostics']])
def test_only_exact_diagnostics_request_can_contact_the_editor(tmp_path, monkeypatch, names):
    calls, ports = [], {}
    root = tmp_path / 'project'
    state = tmp_path / 'exchange'
    root.mkdir()
    state.mkdir()
    monkeypatch.setenv('GODOT_AGENT_MCP_EDITOR_STATE', str(state))
    monkeypatch.setenv('GODOT_AGENT_MCP_DIAGNOSTICS', '1')
    agent = build_agent(root, profile='cli', state_dir=tmp_path / 'state', local_editor=True,
                        configure_ports=lambda values, _: ports.update(values))

    def reply(_, name):
        calls.append(name)
        return dict(status='ok', engine_version='4.8', runtime=dict(status='stopped', items=[
            dict(type=0, message='only-direct-canary')]))

    monkeypatch.setattr(ports['local_editor'], '_exchange', reply)
    out = agent.call('context', dict(sections=names))
    assert not out['ok'] and out['kind'] == 'invalid_input'
    assert calls == [] and not list(state.iterdir()) and 'only-direct-canary' not in str(out)
    direct = agent.call('context', dict(sections=['diagnostics']))
    assert 'only-direct-canary' in str(direct) and calls == ['diagnostics']
    assert 'only-direct-canary' not in str(agent.call('context', dict(sections=['tools'])))
    assert calls == ['diagnostics']
