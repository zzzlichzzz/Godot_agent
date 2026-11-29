"""Recognize an ambiguous, unlabelled JSON line in the accepted assistant frame."""
import json
import re

from selenium.common.exceptions import WebDriverException
from .deepseek_parser import _BLOCKS_JS


# The formatted transcript alone loses the distinction between a plain paragraph
# and a quotation/table cell. Check the same answer, once, before clarifying.
_PLAIN = _BLOCKS_JS + r'''
const answers=__answerBlocks(), root=answers[answers.length-1];
if (!root || !root.getClientRects().length || root.closest('blockquote,pre,li,td') ||
    root.querySelector('blockquote,q,pre,code,ul,ol,table,textarea,[role="textbox"]')) return false;
const lines=s=>s.trim().split(/\r?\n/).map(x=>x.trim()).filter(Boolean).join('\n');
return lines(root.innerText)===lines(arguments[0]);
'''


def _unique(pairs):
    result=dict(pairs)
    if len(result)!=len(pairs): raise ValueError('duplicate key')
    return result


def candidate(driver,frame):
    # Never recover an action from arbitrary page/stream fallback, a code example,
    # or a partial document. This value is only used to ask the model for intent.
    if not frame or frame.get('error') or frame.get('source') or frame.get('actionRaw') is not None: return None
    text=(frame.get('text') or '').strip()
    if not text.endswith('}') or len(text)>10000: return None
    prefix,_,line=text.rpartition('\n')
    if not line.startswith('{') or len(line)>8192: return None
    if any(char in prefix for char in '{}[]`~>') or prefix.count('\n')>1: return None
    # The HTML extractor escapes square brackets once, including literal "[lb]".
    decoded=re.sub(r'\[(lb|rb)\]',lambda m:'[' if m[1]=='lb' else ']',text)
    try:
        obj=json.loads(decoded.rsplit('\n',1)[-1],object_pairs_hook=_unique,parse_constant=_invalid_constant)
    except (ValueError, RecursionError): return None
    if not isinstance(obj,dict) or not isinstance(obj.get('action'),str): return None
    stack=[(obj,0)]
    while stack:
        value,depth=stack.pop()
        if depth>6: return None
        if isinstance(value,(dict,list)):
            stack.extend((v,depth+1) for v in (value.values() if isinstance(value,dict) else value))
    try: return obj if driver.execute_script(_PLAIN,decoded) is True else None
    except WebDriverException: return None


def _invalid_constant(_):
    raise ValueError('not JSON')
