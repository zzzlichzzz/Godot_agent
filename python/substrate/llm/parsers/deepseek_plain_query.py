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
    if not objects:
        return []
    try:
        return objects if driver.execute_script(_PLAIN, _decode(displayed)) is True else []
    except WebDriverException:
        return []


def candidate(driver, frame):
    objects = candidates(driver, frame)
    return objects[0] if len(objects) == 1 else None
