"""Diagnostics consent is bilateral and never implied by local editor access."""
from types import SimpleNamespace

import pytest

from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy
from python.modules.context.local_editor.app import LocalSection
from python.substrate.editor.local_context import LocalEditorContext


def test_diagnostics_requires_direct_request_and_separate_opt_in(tmp_path, monkeypatch):
    port = LocalEditorContext(tmp_path / 'project', tmp_path / 'state')
    calls = []
    monkeypatch.setattr(port, '_mailbox', lambda: calls.append('mailbox'))
    monkeypatch.delenv('GODOT_AGENT_MCP_DIAGNOSTICS', raising=False)
    with pytest.raises(AppError) as exc:
        port.snapshot('diagnostics')
    assert exc.value.details == {'reason': 'no_module'}
    with port.direct_request(), pytest.raises(AppError) as exc:
        port.snapshot('diagnostics')
    assert exc.value.details == {'reason': 'diagnostics_disabled'}
    assert not calls
    monkeypatch.setenv('GODOT_AGENT_MCP_DIAGNOSTICS', '1')
    with pytest.raises(AppError) as exc:
        port.snapshot('diagnostics')
    assert exc.value.details == {'reason': 'no_module'} and not calls


@pytest.mark.parametrize('status', ['diagnostics_disabled', 'unsupported_engine', 'no_bridge', 'arbitrary'])
def test_diagnostics_requires_editor_consent_and_supported_engine(status):
    local = SimpleNamespace(snapshot=lambda _section: dict(status=status, items=['must not leak']))
    section = LocalSection('diagnostics')
    section.bind(SimpleNamespace(port=lambda _name: local, path_policy=PathPolicy()))
    assert section.fragment({}) == dict(available=False,
        reason=status if status in ('diagnostics_disabled', 'unsupported_engine') else 'no_bridge')


def test_diagnostics_revision_covers_only_sanitized_public_data():
    data = dict(status='ok', engine_version='4.8.stable', runtime=dict(status='stopped', items=[
        dict(type=1, sequence=1, message='warning', file='res://game.gd', line=2)]))
    local = SimpleNamespace(snapshot=lambda _section: data)
    section = LocalSection('diagnostics')
    section.bind(SimpleNamespace(port=lambda _name: local, path_policy=PathPolicy()))
    first = section.fragment({})
    data['variables'] = {'private': 'never exposed'}
    assert section.fragment(dict(if_revision=dict(diagnostics=first['revision']))) == dict(
        revision=first['revision'], unchanged=True)
    data['runtime']['items'][0]['line'] = 3
    assert section.fragment({})['revision'] != first['revision']
