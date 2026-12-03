"""Read only explicitly selected private settings; never print or log credentials."""
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit


def opencode_configuration(path):
    text=Path(path).read_text('utf-8-sig')
    pattern=r'("(?:[^"\\]|\\.)*")|//[^\n]*|/\*[\s\S]*?\*/'
    text=re.sub(pattern,lambda match:match.group(1) or '',text)
    tokens=re.findall(r'"(?:[^"\\]|\\.)*"|[^\s]',text)
    text=''.join(value for i,value in enumerate(tokens) if not (
        value==',' and i+1<len(tokens) and tokens[i+1] in ('}',']')))
    return json.loads(text)


def xingchi_settings(path,provider_id='xingchiapi-sol'):
    config=opencode_configuration(path)
    providers=config.get('providers',config.get('provider',{}))
    default=config.get('model','')
    matches=[]
    for pid,row in providers.items():
        if pid!=provider_id:
            continue
        options=row.get('settings',row.get('options',{}))
        endpoint=options.get('baseURL','')
        parsed=urlsplit(endpoint)
        if (parsed.hostname or '').lower() not in ('xingchiapi.com','www.xingchiapi.com','api.xingchiapi.com'):
            continue
        assert parsed.scheme=='https' and not parsed.username and not parsed.query and not parsed.fragment
        if row.get('package','').endswith('/responses') and not endpoint.rstrip('/').endswith('/responses'):
            endpoint=endpoint.rstrip('/')+'/responses'
        models=row.get('models',{})
        model=default.split('/',1)[1] if default.startswith(pid+'/') else next(iter(models),'')
        key=options.get('apiKey','') or next((os.environ[name] for name in row.get('env',[]) if os.environ.get(name)),'')
        assert model and isinstance(key,str) and key and not key.startswith('{'), 'explicit local API settings required'
        matches.append(dict(defaults=dict(provider='custom',model=model),version=1,
            providers=dict(custom=dict(keys=[dict(key=key)],model=model,base_url=endpoint))))
    assert len(matches)==1,'expected exactly one explicitly configured xingchi API destination'
    return matches[0]
