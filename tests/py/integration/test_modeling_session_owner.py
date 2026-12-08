"""Session state has one declared owner and is composed with the document core."""
import pytest
from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.sessions.app import ModelingSessions
from python.runtime.bootstrap import build_agent


def test_editor_core_no_longer_owns_session_state():
    core = ModelingCore()
    assert all(not hasattr(core, name) for name in ('session', 'checkpoint', 'restore', 'reopen'))
    assert core.new('document')['revision'] == 0


def test_runtime_binds_session_owner_to_the_shared_core_port(tmp_path):
    agent = build_agent(str(tmp_path), 'test', state_dir=str(tmp_path / 'state'))
    assert 'modeling.editor' not in agent.disabled()
    assert 'modeling.sessions' not in agent.disabled()
    assert 'modeling.workspace' not in agent.disabled()
    assert 'modeling.ai' not in agent.disabled()


def test_session_owner_binds_without_mutating_or_replacing_document_core():
    document_core = ModelingCore()
    core = ModelingSessions.compose(document_core)
    identity = dict(project_id='project', chat_id='chat', session_id='session', model_id='model')
    session = core.session(core.new('model'), identity)
    restored = core.restore(core.checkpoint(session))
    assert restored.document == session.document
    assert core.reopen(core.checkpoint(session), 'fresh').identity['session_id'] == 'fresh'
    assert not hasattr(document_core, 'session')
    assert core.read(session.document)['elements'] == 0


def test_invalid_core_binding_fails_closed():
    with pytest.raises(AppError, match='document-core port'):
        ModelingSessions.compose(object())


def test_disabling_session_owner_keeps_document_core_available(tmp_path):
    agent = build_agent(str(tmp_path), 'test', settings={'disabled_modules': ['modeling.sessions']},
                        state_dir=str(tmp_path / 'state'))
    disabled = agent.disabled()
    assert 'modeling.editor' not in disabled
    assert 'modeling.sessions' in disabled
    assert 'modeling.workspace' in disabled
    assert 'modeling.ai' in disabled
