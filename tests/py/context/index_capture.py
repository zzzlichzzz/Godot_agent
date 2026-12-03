"""Explicit captured enumeration inputs and root-only index wire transport."""
from contextlib import contextmanager
import json
import os
import re
from unittest.mock import patch


def capture_walk(walk, root, topdown=True, onerror=None, followlinks=False):
    if topdown is not True:
        raise ValueError('capture requires top-down enumeration')
    for base, directories, files in walk(root, topdown=topdown, onerror=onerror,
                                        followlinks=followlinks):
        for name in directories + files:
            if not isinstance(name, str) or not name or '/' in name or '\\' in name:
                raise ValueError('name outside captured enumeration dialect')
        directories.sort(key=lambda name: (name.casefold(), name))
        yield base, directories, sorted(files, key=lambda name: (name.casefold(), name))


class _IndexOsView:
    def __init__(self, original):
        self._original = original

    def __getattr__(self, name):
        return getattr(self._original, name)

    def walk(self, *args, **kwargs):
        # Resolve at call time: retain active forbidden-read/walk tracing.
        return capture_walk(self._original.walk, *args, **kwargs)


@contextmanager
def captured_index_inputs(index):
    with patch.object(index, 'os', _IndexOsView(index.os)):
        yield


def _captured_root(record, sandbox, separator, target_separator):
    if separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported root separator')
    if not isinstance(record, dict) or not isinstance(record.get('files'), list):
        raise ValueError('unexpected index object')
    if record.get('root') != str(sandbox) + separator + 'project':
        raise ValueError('unexpected index root')
    return str(sandbox) + target_separator + 'project'


def transport_index_record(record, sandbox, *, separator=os.sep, target_separator='\\'):
    root = _captured_root(record, sandbox, separator, target_separator)
    return dict(record, root=root)


def transport_search_call(args, kwargs, sandbox, *, separator=os.sep, target_separator='\\'):
    """Transport the observer's first root argument, never native search input."""
    if not isinstance(args, (list, tuple)) or len(args) != 2 or not isinstance(kwargs, dict):
        raise ValueError('unexpected search call metadata')
    if separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported root separator')
    if args[0] != str(sandbox) + separator + 'project':
        raise ValueError('unexpected search call root')
    return {'args': [str(sandbox) + target_separator + 'project', args[1]], 'kwargs': dict(kwargs)}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate index key')
        result[key] = value
    return result


def transport_index_bytes(raw, sandbox, *, separator=os.sep, target_separator='\\'):
    try:
        record = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ValueError('unexpected index encoding') from error
    root = _captured_root(record, sandbox, separator, target_separator)
    matches = list(re.finditer(rb'(?<!\\)"root"\s*:\s*("(?:[^"\\]|\\.)*")', raw))
    if len(matches) != 1:
        raise ValueError('ambiguous index root token')
    match = matches[0]
    native = json.dumps(record['root'], ensure_ascii=False).encode('utf-8')
    if match.group(1) != native:
        raise ValueError('unexpected root token format')
    replacement = json.dumps(root, ensure_ascii=False).encode('utf-8')
    return raw[:match.start(1)] + replacement + raw[match.end(1):]
