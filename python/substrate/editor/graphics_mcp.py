"""Graphics-specific resource/scope over the existing owned MCP lease lifecycle."""
from contextlib import contextmanager
from copy import deepcopy
from time import time, monotonic
from python.kernel.errors import AppError
from .modeling_mcp import ModelingMCP

URI='godot-agent://graphics/connection'


class GraphicsMCP(ModelingMCP):
    def __init__(self,store,links,authority,drafts):
        super().__init__(store,links,authority,None)
        self.drafts=drafts

    def resource(self):
        if self._unavailable or not self.connection_id: return dict(available=False,reason='Graphics MCP unavailable.')
        with self.store.locked():
            row=self.links.load(self.connection_id)
            result={k:row[k] for k in ('connection_id','project_id','client','status')}
            result.update(images=True,consent='not_requested',instructions='Select this connection in Graphics AI/MCP, approve '
                'selected artwork pixel context, then load graphics_skill. No file/manual authority. Client controls onward transmission.')
            grant=row['grant']
            if not grant: return result
            result['consent']=grant['status']
            if row['status']!='connected' or grant['status']!='approved': return result
            if not grant['approved_at']<=time()<grant['expires_at']: return dict(result,consent='expired')
            scope=grant['scope']; identity=scope['context']['identity']; cp=self.store.load(identity['document_id'])
            draft=self.drafts.load(scope['draft_id'])
            if not cp or cp['session']['closed'] or cp['session']['identity']!=identity: return dict(result,consent='stale')
            if draft and draft['status']=='accepted':
                return dict(result,consent='applied',completion=dict(draft_id=scope['draft_id'],working_revision=cp['session']['document']['revision']))
            if cp['session']['document']['revision']!=scope['context']['revision']: return dict(result,consent='stale')
            return dict(result,scope=deepcopy(scope),remaining_commands=32-len(grant['calls']))

    @contextmanager
    def scope(self):
        with self.store.locked():
            row=self.links.load(self.connection_id) if self.connection_id else None
            grant=row.get('grant') if row else None
            if not row or row['status']!='connected' or not grant or grant['status']!='approved' or not grant['approved_at']<=time()<grant['expires_at']:
                raise AppError('unavailable','Approve this MCP client separately in Graphics first.')
            scope=deepcopy(grant['scope']); expires=grant['expires_at']
        deadline=monotonic()+max(0,min(300,expires-time()))
        with self.authority.approve(scope,cancelled=lambda:monotonic()>=deadline),self.authority.grant(scope['context']['identity']['chat_id']):
            yield
