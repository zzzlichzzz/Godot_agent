"""Process-local gate for provider-created modeling drafts."""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from time import monotonic
from python.kernel.errors import AppError


class ModelingAIAuthority:
    def __init__(self, feature='modeling', seconds=120):
        if (feature, seconds) not in (('modeling', 120), ('graphics', 300), ('graphics_animation', 300)):
            raise ValueError('Unsupported AI authority policy')
        self.seconds = seconds
        self._active = ContextVar(feature+'_ai_scope', default=None)
        self._consent = ContextVar(feature+'_approved_context', default=None)

    def approved(self, ticket_id):
        approved = self._consent.get()
        if not approved or approved[0].get('ticket_id')!=ticket_id:
            raise AppError('denied', 'Нет отдельного согласия на modeling context.')
        scope, deadline, cancelled = approved
        if monotonic()>=deadline or cancelled():
            raise AppError('conflict', 'Modeling turn отменён или истёк; поздний ответ не применяется.')
        return deepcopy(scope)

    def require(self, chat_id=None):
        active = self._active.get()
        if not isinstance(active, str) or active != chat_id:
            raise AppError('unavailable', 'AI modeling требует отдельного одобренного panel/MCP scope.')
        scope = self.approved(self._consent.get()[0]['ticket_id'])
        if scope['context']['identity']['chat_id']!=chat_id:
            raise AppError('denied', 'Modeling context принадлежит другому чату.')
        return scope

    def stopped(self):
        consent=self._consent.get()
        return consent is None or monotonic()>=consent[1] or consent[2]()

    @contextmanager
    def approve(self, scope, cancelled=lambda:False):
        # Only trusted channel code enters this scope after a server-owned decision.
        token = self._consent.set((deepcopy(scope), monotonic()+self.seconds, cancelled))
        try:
            yield
        finally:
            self._consent.reset(token)

    @contextmanager
    def grant(self, chat_id):
        if not isinstance(chat_id, str) or not chat_id:
            raise AppError('unavailable', 'Для AI modeling нужен выбранный чат панели.')
        approved = self._consent.get()
        if not approved or self.approved(approved[0]['ticket_id'])['context']['identity']['chat_id']!=chat_id:
            raise AppError('denied', 'Чат не совпадает с отдельным modeling consent.')
        token = self._active.set(chat_id)
        try:
            yield
        finally:
            self._active.reset(token)
