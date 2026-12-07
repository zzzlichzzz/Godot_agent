"""MCP transport binding. Only an already approved connection can enter AI scope."""
from contextlib import contextmanager
from copy import deepcopy
from time import time,monotonic
from uuid import uuid4
from python.kernel.errors import AppError

URI='godot-agent://modeling/connection'


class ModelingMCP:
    def __init__(self,store,links,authority,core):
        self.store,self.links,self.authority=store,links,authority
        self.core=core
        self.connection_id=None
        self._lease=None
        self._closed=False
        self._unavailable=False

    def start(self,client):
        if self.connection_id is not None or self._closed:return
        try:
            with self.store.locked():
                active=sum(self.links.load(id)['status']=='connected' and self.links.live(id)
                           for id in self.links.ids())
                if active>=8:raise AppError('unavailable','Лимит восьми MCP-соединений.')
                id=uuid4().hex
                lease=self.links.lease(id)
                if not lease.acquire():raise AppError('conflict','MCP lease недоступен.')
                self._lease=lease
                name=client.get('name','unknown') if isinstance(client,dict) else 'unknown'
                name=''.join(c for c in str(name) if c.isprintable())[:80]
                now=time()
                self.links.save(id,None,dict(version=1,connection_id=id,project_id=self.store.project_id,
                    client=name,status='connected',created_at=now,updated_at=now,grant=None))
                self.connection_id=id
        except (AppError,OSError,ValueError,TypeError,KeyError):
            self._unavailable=True
            if self._lease:self._lease.release()

    def resource(self):
        if self._unavailable or self.connection_id is None:
            return dict(available=False,reason='Modeling MCP unavailable; ordinary tools remain available.')
        with self.store.locked():
            row=self.links.load(self.connection_id)
            result={k:row[k] for k in ('connection_id','project_id','client','status')}
            result.update(images=False,consent='not_requested',instructions=
                'Choose this connection in the Modeling tab and explicitly approve exact text context. '
                'The MCP client controls onward provider transmission; no file or manual authority is granted.')
            grant=row['grant']
            if grant:
                result['consent']=grant['status']
                if grant['status'] in ('approved','offered'):
                    now=time()
                    if grant['approved_at']<=now<grant['expires_at'] and row['status']=='connected':
                        scope=grant['scope']
                        cp=self.store.load(scope['context']['identity']['model_id'])
                        session=self.core.restore(cp['session']) if cp else None
                        if session and not session.closed and session.identity==scope['context']['identity']:
                            completed=next((item.get('result') for item in grant['calls'].values()
                                if (item.get('result') or {}).get('state')=='APPLIED'),None)
                            if grant['status']=='offered' and completed:
                                result.update(consent='applied',completion=deepcopy(completed))
                                return result
                            current=dict(self.core.context(session.document,scope['context']['ids'],
                                         scope['context']['fields']),identity=session.identity)
                            if current==scope['context']:
                                result.update(scope=deepcopy(scope),remaining_commands=8-len(grant['calls']),
                                    expires_at=grant['expires_at'],
                                    remaining_seconds=max(0,min(120,grant['expires_at']-now)))
                            else:result['consent']='stale'
                        else:result['consent']='stale'
                    else:result['consent']='expired'
            return result

    @contextmanager
    def scope(self):
        with self.store.locked():
            row=self.links.load(self.connection_id) if self.connection_id else None
            grant=row.get('grant') if row else None
            if (not row or row['status']!='connected' or not grant or
                grant['status'] not in ('approved','offered') or
                not grant['approved_at']<=time()<grant['expires_at']):
                raise AppError('unavailable','Для этого MCP-соединения нет отдельного согласия во вкладке.')
            # The application rechecks live state; completed retries must not need the old revision.
            scope=deepcopy(grant['scope']);expires=grant['expires_at']
        deadline=monotonic()+max(0,min(120,expires-time()))
        with self.authority.approve(scope,cancelled=lambda:monotonic()>=deadline),self.authority.grant(scope['context']['identity']['chat_id']):
            yield

    def close(self):
        if self._closed:return
        self._closed=True
        try:
            if self.connection_id is not None:
                with self.store.locked():
                    row=self.links.load(self.connection_id)
                    before=self.store.digest(row)
                    row['status']='closed';row['updated_at']=time()
                    if row['grant']:row['grant']['status']='revoked'
                    self.links.save(self.connection_id,before,row)
        finally:
            if self._lease:self._lease.release()
