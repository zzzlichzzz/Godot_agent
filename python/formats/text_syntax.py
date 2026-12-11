"""Syntax checks shared by text transaction preparation and verify. No execution or IO."""
import json


def python_issue(text, path):
    try:
        compile(text, path, 'exec')
    except Exception as exc:
        detail = str(exc)
        if isinstance(exc, SyntaxError) and exc.filename and exc.lineno is not None:
            # SyntaxError.__str__ strips filenames using the host's separators.
            detail = '%s (%s, line %s)' % (exc.msg, exc.filename, exc.lineno)
        return 'python syntax: %s' % detail
    return None


def _pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('duplicate JSON key: %s' % key)
        value[key] = item
    return value


def json_issue(text, loads=json.loads):
    try:
        loads(text, object_pairs_hook=_pairs)
    except Exception as exc:
        return 'json syntax: %s' % exc
    return None
