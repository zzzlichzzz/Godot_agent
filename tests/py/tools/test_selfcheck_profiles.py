"""Module acceptance uses its declared environment and real opt-in adapters."""
import os
from types import SimpleNamespace

import pytest

from tools import selfcheck


@pytest.mark.parametrize('environment,profile', [
    ('*', 'test'), ('editor', 'editor'), ('headless', 'headless'), ('cli', 'cli'),
])
@pytest.mark.parametrize('disabled', [False, True])
def test_module_check_uses_declared_profile_and_keeps_activation_failures(
        monkeypatch, tmp_path, environment, profile, disabled):
    from python.runtime import bootstrap

    here = tmp_path / 'module'
    (here / 'tests').mkdir(parents=True)
    spec = SimpleNamespace(id='sample.contribution', environment=environment,
                           provides_tools=(), contributes_to=('context',), requires_ports=())
    monkeypatch.setattr(selfcheck, '_spec', lambda _: (spec, ''))
    monkeypatch.setattr(selfcheck, 'corpus_folders', lambda _: [])
    calls = []

    def build_agent(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(disabled=lambda: {spec.id: 'missing required port'} if disabled else {})

    monkeypatch.setattr(bootstrap, 'build_agent', build_agent)
    status, detail = selfcheck.check_module(spec.id, here)
    assert len(calls) == 1 and calls[0]['profile'] == profile
    assert status == ('fail' if disabled else 'ok'), detail
    if disabled:
        assert 'missing required port' in detail


def test_local_editor_check_activates_real_cli_contribution_without_enabling_other_profiles(monkeypatch):
    from python.runtime.bootstrap import build_agent

    monkeypatch.delenv('GODOT_AGENT_MCP_EDITOR_STATE', raising=False)
    for profile in ('test', 'cli'):
        agent = build_agent(project_root=str(selfcheck.FIXTURE_PROJECT), profile=profile)
        assert 'context.local_editor' in agent.disabled()
    status, detail = selfcheck.check_module('context.local_editor', selfcheck.module_dir('context.local_editor'))
    assert status == 'ok', detail
    assert 'GODOT_AGENT_MCP_EDITOR_STATE' not in os.environ
