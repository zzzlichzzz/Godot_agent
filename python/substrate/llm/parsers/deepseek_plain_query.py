"""Recognize ambiguous, unlabelled JSON lines in the accepted assistant frame."""
import json
import re

from selenium.common.exceptions import WebDriverException
from .deepseek_parser import _BLOCKS_JS
from .action_spellings import normalize, unique, invalid_constant


# The formatted transcript alone loses the distinction between a plain paragraph
# and a quotation/table cell. Check the same answer, once, before clarifying.
_PLAIN = _BLOCKS_JS + r'''
const answers=__answerBlocks(), root=answers[answers.length-1];
if (!root || !root.getClientRects().length || root.closest('blockquote,pre,li,td') ||
    root.querySelector('blockquote,q,pre,code,ul,ol,table,textarea,[role="textbox"]')) return false;
const lines=s=>s.trim().split(/\r?\n/).map(x=>x.trim()).filter(Boolean).join('\n');
return lines(root.innerText)===lines(arguments[0]);
'''
# Some DeepSeek replies put a bare action JSON object in its own paragraph after
# prose. The regular projection above deliberately rejects inline-code formatting
# anywhere in the answer; this narrower DOM proof allows code in *other* paragraphs
# but accepts only a terminal run of standalone JSON paragraphs. Links contribute
# visible child text only; hrefs are never read as action bytes.
_TERMINAL_JSON_PARAGRAPHS = _BLOCKS_JS + r'''
const answers=__answerBlocks(), root=answers[answers.length-1];
if (!root || !root.getClientRects().length || root.closest('blockquote,pre,li,td,table') ||
    root.closest('[hidden],[aria-hidden="true"],[inert]')) return [];
const paras=Array.from(root.querySelectorAll('p'));
const text=p=>(p.innerText||'').trim();
const blocked=p=>!p.getClientRects().length || p.closest(
    'blockquote,q,pre,li,td,table,[hidden],[aria-hidden="true"],[inert]') ||
    p.querySelector('pre,code,blockquote,q,ul,ol,table,textarea,[role="textbox"]');
const nonempty=paras.map(p=>({p,t:text(p)})).filter(x=>x.t);
if (!nonempty.length) return [];
let end=nonempty.length;
const done=x=>x==='===DONE===';
if (done(nonempty[end-1].t)) end--;
const out=[];
while (end>0 && out.length<6) {
    const row=nonempty[end-1], value=row.t;
    if (blocked(row.p) || value.length>8192 || value[0]!=='{' || value[value.length-1]!=='}') break;
    out.unshift(value); end--;
}
if (!out.length || out.length>5) return [];
const lines=(root.innerText||'').split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
const suffix=(done(lines[lines.length-1]) ? lines.slice(0,-1) : lines).slice(-out.length);
if (JSON.stringify(suffix)!==JSON.stringify(out)) return [];
return out;
'''
_DONE = re.compile(r'(?:===DONE===|\[(?:code|b|i)\]\s*===DONE===\s*\[/(?:code|b|i)\])\s*\Z', re.IGNORECASE)
_MAX_ACTIONS = 5


def _decode(text):
    # The HTML extractor escapes square brackets once, including literal "[lb]".
    return re.sub(r'\[(lb|rb)\]', lambda m: '[' if m[1] == 'lb' else ']', text)


def _bounded(value):
    stack = [(value, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > 6:
            return False
        if isinstance(value, (dict, list)):
            stack.extend((v, depth + 1) for v in (value.values() if isinstance(value, dict) else value))
    return True


def _json_lines(text):
    """Return every complete JSON object on its own line, or None."""
    lines = text.split('\n')
    first = next((i for i, line in enumerate(lines) if line.strip().startswith('{')), None)
    if first is None:
        return None
    prefix = '\n'.join(lines[:first])
    if any(char in prefix for char in '{}[]`~>') or prefix.count('\n') > 1:
        return None
    body = [line.strip() for line in lines[first:] if line.strip()]
    if not 1 <= len(body) <= _MAX_ACTIONS:
        return None
    objects = []
    for line in body:
        if not line.startswith('{') or not line.endswith('}') or len(line) > 8192:
            return None
        try:
            obj = json.loads(line, object_pairs_hook=unique, parse_constant=invalid_constant)
            normalize(obj)
        except (ValueError, RecursionError):
            return None
        if not isinstance(obj, dict) or not isinstance(obj.get('action'), str) or not _bounded(obj):
            return None
        objects.append(obj)
    return objects


def candidates(driver, frame):
    # Never recover an action from arbitrary page/stream fallback, a code example,
    # or a partial document. These values are only used to ask the model for intent.
    if not frame or frame.get('error') or frame.get('source') or frame.get('actionRaw') is not None:
        return []
    displayed = (frame.get('text') or '').strip()
    text = _decode(_DONE.sub('', displayed).strip())
    if not text.endswith('}') or len(text) > 10000:
        return []
    objects = _json_lines(text)
    try:
        if objects and driver.execute_script(_PLAIN, _decode(displayed)) is True:
            return objects
        paragraphs=driver.execute_script(_TERMINAL_JSON_PARAGRAPHS, _decode(displayed))
    except WebDriverException:
        return []
    if not isinstance(paragraphs,list) or not 1<=len(paragraphs)<=_MAX_ACTIONS:
        return []
    # Bind the DOM paragraphs to the accepted extraction frame. The DOM's visible
    # text (including anchor child text) must be present as a whole line; never
    # substitute link hrefs or stale/unrendered content.
    shown_lines=[line.strip() for line in _decode(displayed).split('\n') if line.strip()]
    out=[]
    for line in paragraphs:
        if not isinstance(line,str) or line not in shown_lines:
            return []
        found=_json_lines(line)
        if not found or len(found)!=1:
            return []
        out.extend(found)
    return out if len(out)<=_MAX_ACTIONS else []


def candidate(driver, frame):
    objects = candidates(driver, frame)
    return objects[0] if len(objects) == 1 else None
