"""Trusted native-route scope. Never a wire argument, token, or provider tool."""
from contextlib import contextmanager
from contextvars import ContextVar
import hmac
from python.substrate.fs.modeling_identity import project_digest
from python.kernel.errors import AppError


class ModelingManual:
    def __init__(self, project_root, *, feature='modeling', label='Моделирование'):
        if feature not in ('modeling', 'graphics', 'graphics_animation'):
            raise ValueError('Unsupported native workspace authority')
        self._scope = ContextVar(feature+'_manual', default=False)
        self._label = label
        self.project_header = project_digest(project_root)

    def matches_project(self, value):
        return isinstance(value, str) and len(value)==64 and value.isascii() and hmac.compare_digest(value, self.project_header)

    def require(self):
        if not self._scope.get():
            raise AppError('unavailable', 'Ручное действие требует вкладки «'+self._label+'».',
                           hint='Откройте основную вкладку редактора; ИИ работает только с черновиком.')

    @contextmanager
    def grant(self):
        token = self._scope.set(True)
        try:
            yield
        finally:
            self._scope.reset(token)
