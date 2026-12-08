"""Animation MCP resource and 300-second scope over the animation namespace."""
from contextlib import contextmanager
from copy import deepcopy
from time import monotonic, time
from python.kernel.errors import AppError
from .modeling_mcp import ModelingMCP


URI = 'godot-agent://graphics-animation/connection'


class AnimationMCP(ModelingMCP):
    def __init__(self, store, links, authority, drafts):
        super().__init__(store, links, authority, None)
        self.drafts = drafts

    def resource(self):
        if self._unavailable or not self.connection_id:
            return dict(available=False, reason='Animation MCP unavailable.')
        with self.store.locked():
            row = self.links.load(self.connection_id)
            result = {key: row[key] for key in ('connection_id', 'project_id', 'client', 'status')}
            result.update(images=True, consent='not_requested', instructions=
                'Select this connection in the Animation tab and approve exact animation context. '
                'No file/manual authority is granted; the client controls onward transmission.')
            grant = row.get('grant')
            if not grant:
                return result
            result['consent'] = grant['status']
            if row['status'] != 'connected' or grant['status'] != 'approved':
                return result
            now = time()
            if not grant['approved_at'] <= now < grant['expires_at']:
                return dict(result, consent='expired')
            scope = grant['scope']
            identity = scope['context']['identity']
            checkpoint = self.store.load(identity['document_id'])
            if not checkpoint or checkpoint['session']['closed'] or checkpoint['session']['identity'] != identity:
                return dict(result, consent='stale')
            draft = self.drafts.load(scope['draft_id'])
            if draft and draft.get('status') == 'accepted':
                return dict(result, consent='applied', completion=dict(
                    draft_id=scope['draft_id'], working_revision=checkpoint['session']['document']['revision']))
            document = checkpoint['session']['document']
            expected = scope['context']
            current = dict(identity=checkpoint['session']['identity'],
                kind=document.get('kind'), revision=document.get('revision'),
                width=document.get('width'), height=document.get('height'),
                name=document.get('name'), loop=document.get('loop'),
                frames=[dict(id=frame.get('id'), name=frame.get('name'),
                    duration_ms=frame.get('duration_ms')) for frame in document.get('frames', [])])
            # The animation owner validates the complete source hash before edits;
            # the transport only compares the bounded context envelope it can read
            # without importing another module's domain implementation.
            if any(current.get(key) != expected.get(key) for key in
                   ('identity', 'kind', 'revision', 'width', 'height', 'name', 'loop', 'frames')):
                return dict(result, consent='stale')
            return dict(result, scope=deepcopy(scope), remaining_commands=32-len(grant['calls']),
                        expires_at=grant['expires_at'], remaining_seconds=max(0, min(300, grant['expires_at']-now)))

    @contextmanager
    def scope(self):
        with self.store.locked():
            row = self.links.load(self.connection_id) if self.connection_id else None
            grant = row.get('grant') if row else None
            if (not row or row['status'] != 'connected' or not grant or
                    grant['status'] != 'approved' or
                    not grant['approved_at'] <= time() < grant['expires_at']):
                raise AppError('unavailable', 'Для анимации нет отдельного одобренного MCP-согласия.')
            scope = deepcopy(grant['scope'])
            expires = grant['expires_at']
        deadline = monotonic() + max(0, min(300, expires-time()))
        with self.authority.approve(scope, cancelled=lambda: monotonic() >= deadline), \
             self.authority.grant(scope['context']['identity']['chat_id']):
            yield
