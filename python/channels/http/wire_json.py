"""One unambiguous JSON document for both HTTP guards and the endpoint."""
import math
from flask.json.provider import DefaultJSONProvider


def _object(pairs):
    obj=dict(pairs)
    if len(obj)!=len(pairs):raise ValueError('duplicate JSON field')
    return obj


def _values(value, depth=0):
    if depth>128:raise ValueError('JSON nesting limit')
    if isinstance(value,str):value.encode('utf-8')
    elif isinstance(value,dict):
        for key,item in value.items():
            key.encode('utf-8');_values(item,depth+1)
    elif isinstance(value,list):
        for item in value:_values(item,depth+1)
    elif isinstance(value,float) and not math.isfinite(value):raise ValueError('nonfinite JSON number')


class WireJSON(DefaultJSONProvider):
    def loads(self, s, **kwargs):
        if isinstance(s,bytes):s=s.decode('utf-8')
        try:value=super().loads(s,object_pairs_hook=_object,**kwargs)
        except RecursionError:raise ValueError('JSON nesting limit') from None
        _values(value)
        return value
