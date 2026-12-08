"""Composition-only adapter for the pure Modeling revision/history state machine."""
from python.kernel.errors import AppError
from . import checkpoint as checkpoints
from .session import Session


_CORE_METHODS = ('model_error', 'validate_identifier', 'validate_integer', 'require_keys',
                 'validate', 'serialize_owned', 'transition')


class SessionCore:
    """Session API layered over, but not merged into, the document core port."""
    def __init__(self, document_core):
        self._document_core = document_core

    def __getattr__(self, name):
        return getattr(self._document_core, name)

    def session(self, document, identity):
        return Session(document, identity, self._document_core)

    def checkpoint(self, session):
        return checkpoints.checkpoint(session)

    def restore(self, value):
        return checkpoints.restore(value, self._document_core)

    def reopen(self, value, session_id):
        return checkpoints.reopen(value, session_id, self._document_core)


class ModelingSessions:
    """No filesystem or authority; bind state operations to the shared core."""
    @staticmethod
    def compose(document_core):
        if any(not callable(getattr(document_core, name, None)) for name in _CORE_METHODS):
            raise AppError('unavailable', 'Modeling session state requires the declared document-core port.')
        return SessionCore(document_core)


def build_sessions(_read_files):
    return ModelingSessions()
