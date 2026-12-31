"""Legacy scene_deps facts, not a new grammar or a consumer-local parser.

Col0/static/newline/Unicode/comment/literal quirks are deliberate. Native capture:
scene_deps.py:69-70,175-176,211-224,237-241, ba0535d4 (C.5 manifest).
"""
import re

from python.formats.gdscript.tokens import tokenize

_HANDLER_RE=re.compile(r'^(?:static\s+)?func\s+(_on_\w+)\s*\(',re.M)
_CUSTOM_SIGNAL_RE=re.compile(r'^\s*signal\s+(\w+)',re.M)
_CHAIN_RE=re.compile(r'(?P<sender>\$[%\w/]+|%\w+|get_node\(\s*["\'][^"\']+["\']\s*\)|\w+)\s*\.\s*(?P<signal>\w+)\s*\.\s*connect\s*\((?P<args>.*)\)')
_DIRECT_RE=re.compile(r'\bconnect\s*\(\s*["\'](?P<signal>[^"\']+)["\']\s*,(?P<args>.*)\)')
_EMIT_RE=re.compile(r'(?P<sender>\$[%\w/]+|%\w+|\w+)\s*\.\s*(?P<signal>\w+)\s*\.\s*emit\s*\(')
_EMIT_SIGNAL_RE=re.compile(r'\bemit_signal\s*\(\s*["\'](?P<signal>[^"\']+)["\']')


def handlers(script_text):
    return list(dict.fromkeys(_HANDLER_RE.findall(script_text or '')))


def custom_signals(script_text):
    return set(_CUSTOM_SIGNAL_RE.findall(script_text or ''))


def method_connected(script_text,method):
    """Literal string OR word on a connect(/Callable( line, including comments."""
    q1,q2='"%s"'%method,"'%s'"%method
    word=re.compile(r'\b%s\b'%re.escape(method))
    if q1 in script_text or q2 in script_text:
        return True
    return any(('connect(' in line or 'Callable(' in line) and word.search(line)
               for line in script_text.splitlines())


def _method_arg(args):
    quoted = re.search(r'["\'](_?\w+)["\']', args or '')
    if quoted:
        return quoted.group(1), True
    direct = re.match(r'\s*(_?\w+)\s*(?:\)|$)', args or '')
    if direct:
        # A conventional _on_* callable is a statically named handler. A
        # generic identifier may be a variable and remains uncertain.
        return direct.group(1), direct.group(1).startswith('_')
    return None, False


def _confidence(sender, literal_method):
    if sender.startswith(('$', '%')) and literal_method:
        return 'proven'
    if sender.startswith('get_node(') and literal_method:
        return 'probable'
    return 'uncertain'


def signal_links(script_text):
    """Conservative code-side connect/emit facts with an explicit confidence."""
    result = []
    masked = list(script_text or '')
    for token in tokenize(script_text or ''):
        if token['kind'] == 'string':
            for index in range(token['start'], token['end']):
                if masked[index] != '\n':
                    masked[index] = ' '
    original_lines = (script_text or '').splitlines()
    for number, raw in enumerate(''.join(masked).splitlines(), 1):
        line = raw.split('#', 1)[0]
        original = original_lines[number - 1].split('#', 1)[0] if number <= len(original_lines) else ''
        match = _CHAIN_RE.search(line)
        if match:
            method, literal = _method_arg(match.group('args'))
            result.append({'line': number, 'sender': match.group('sender'),
                           'signal': match.group('signal'), 'method': method,
                           'kind': 'connect',
                           'confidence': _confidence(match.group('sender'), literal)})
        else:
            match = _DIRECT_RE.search(line)
            if match:
                method, literal = _method_arg(match.group('args'))
                result.append({'line': number, 'sender': 'self',
                               'signal': match.group('signal'), 'method': method,
                               'kind': 'connect',
                               'confidence': 'proven' if literal else 'uncertain'})
        match = _EMIT_RE.search(line)
        if match:
            result.append({'line': number, 'sender': match.group('sender'),
                           'signal': match.group('signal'), 'method': None,
                           'kind': 'emit', 'confidence': 'proven'
                           if match.group('sender').startswith(('$', '%')) else 'uncertain'})
        # The signal name is intentionally a literal string argument. Read it
        # from the original line after the code scan has masked other strings.
        match = _EMIT_SIGNAL_RE.search(original)
        if match:
            result.append({'line': number, 'sender': 'self', 'signal': match.group('signal'),
                           'method': None, 'kind': 'emit', 'confidence': 'proven'})
    return result
