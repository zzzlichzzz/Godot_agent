"""Private MCP connection/consent envelopes, using the workspace WAL and quota."""
import math
import os
import re
from python.kernel.errors import AppError
from .os_lease import OSLease

NAME=re.compile(r'^[a-f0-9]{32}$')


class ModelingLinks:
    def __init__(self,store,max_calls=8):
        if max_calls not in (8,32):raise ValueError('Unsupported MCP call limit')
        self.max_calls=max_calls
        self.store=store
        self.root=os.path.join(store.root,'mcp')

    def _path(self,id):
        if not isinstance(id,str) or not NAME.fullmatch(id):
            raise AppError('invalid_input','Некорректный ID MCP-соединения.')
        return os.path.join(self.root,id+'.json')

    def load(self,id):
        value=self.store._load(self._path(id))
        if value is None:return None
        fields={'version','connection_id','project_id','client','status','created_at','updated_at','grant'}
        if (not isinstance(value,dict) or set(value)!=fields or value['version']!=1 or
            value['connection_id']!=id or value['project_id']!=self.store.project_id or
            value['status'] not in ('connected','closed') or not isinstance(value['client'],str) or
            len(value['client'])>80 or any(type(value[k]) not in (int,float) or
            not math.isfinite(value[k]) for k in ('created_at','updated_at'))):
            raise AppError('conflict','Повреждено private MCP-соединение.')
        grant=value['grant']
        if grant is not None and (not isinstance(grant,dict) or
            set(grant)!={'status','scope','created_at','approved_at','expires_at','calls'} or
            grant['status'] not in ('prepared','approved','offered','revoked') or
            not isinstance(grant['scope'],dict) or not isinstance(grant['calls'],dict) or
            len(grant['calls'])>self.max_calls or any(type(grant[k]) not in (int,float) or
            not math.isfinite(grant[k]) for k in ('created_at','approved_at','expires_at'))):
            raise AppError('conflict','Повреждено отдельное MCP-согласие.')
        return value

    def save(self,id,before,value):
        self.store._save(self._path(id),before,value)

    def ids(self):
        if not os.path.isdir(self.root):return []
        return sorted({name.split('.')[0] for name in os.listdir(self.root)
            if name.endswith(('.json','.intent')) and NAME.fullmatch(name.split('.')[0])})

    def lease(self,id):
        return OSLease(self._path(id)+'.lease')

    def live(self,id):
        lease=self.lease(id)
        if not lease.acquire():return True
        lease.release()
        return False
