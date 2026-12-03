"""In-memory failure evidence; delegate every genuine call without substituting IO."""
import builtins
from contextlib import ExitStack, contextmanager
import json
import sys
from types import FunctionType
from unittest.mock import patch


def _binding(function):
    code = getattr(function, '__code__', None)
    return {'module': getattr(function, '__module__', None),
            'name': getattr(function, '__qualname__', type(function).__name__),
            'source': code.co_filename if code else None}


def _event(port, args, kwargs):
    event = {'port': port}
    if port == 'scan_policy' and args and isinstance(args[0], dict):
        classification = args[0]
        event.update(path=classification.get('path'), absolute=classification.get('absolute_path'),
                     kind=classification.get('kind'))
        if len(args) > 1:
            event['access'] = args[1]
        for index, name in ((2, 'allow_addons'), (3, 'allow_self_edit')):
            if len(args) > index:
                event[name] = args[index]
    elif port == 'scan_filter' and len(args) >= 4:
        event.update(path=str(args[2]), root=str(args[3]),
                     dirs_before=len(args[0]), files_before=len(args[1]))
    else:
        if args:
            event['path' if port in ('policy', 'open') else 'root'] = str(args[0])
        if len(args) > 1:
            event['mode' if port == 'open' else 'argument'] = str(args[1])
    event['options'] = {key: value if isinstance(value, (str, int, bool, type(None))) else str(value)
                        for key, value in kwargs.items()}
    return event


def _summarize(port, result, event, args):
    event['result_type'] = type(result).__name__
    if port in ('policy', 'scan_policy') and type(result) is bool:
        event['allowed'] = result
    elif port == 'scan_filter' and len(args) >= 2:
        event.update(dirs_after=len(args[0]), files_after=len(args[1]))
    elif port == 'fragments' and isinstance(result, list):
        event['lines'] = len(result)
        event['chars'] = sum(len(line) for line in result if isinstance(line, str))
    elif port == 'search' and isinstance(result, tuple) and len(result) == 2:
        rows, truncated = result
        if isinstance(rows, list):
            event['rows'] = len(rows)
            event['paths'] = [row.get('path') for row in rows[:24] if isinstance(row, dict)]
        if type(truncated) is bool:
            event['truncated'] = truncated


@contextmanager
def capture_default_ask(librarian, *, limit=192):
    """Trace the existing layer/search/policy bindings and their exact IO delegates."""
    if type(limit) is not int or not 1 <= limit <= 256:
        raise ValueError('invalid diagnostic event limit')
    names = {'fragments': '_fragments', 'search': 'search_project_text',
             'policy': 'can_read_project_path'}
    originals = {port: getattr(librarian, name) for port, name in names.items()}
    trace = {'bindings': {port: _binding(fn) for port, fn in originals.items()},
             'calls': [], 'dropped_events': 0}

    def wrap(port, function):
        def delegated(*args, **kwargs):
            event = None
            if len(trace['calls']) < limit:
                event = _event(port, args, kwargs)
                trace['calls'].append(event)
            else:
                trace['dropped_events'] += 1
            try:
                result = function(*args, **kwargs)
            except Exception as error:
                if event is not None:
                    event.update(error_type=type(error).__name__, error=str(error))
                raise
            if event is not None:
                _summarize(port, result, event, args)
            return result
        return delegated

    with ExitStack() as stack:
        search = originals['search']
        if isinstance(search, FunctionType) and search.__module__ == 'python.substrate.project.project_tools':
            namespace = search.__globals__
            module = sys.modules.get(search.__module__)
            trace['search_globals_registered'] = module is not None and vars(module) is namespace
            if trace['search_globals_registered']:
                real_open = namespace.get('open', builtins.open)
                trace['bindings']['search_open'] = _binding(real_open)
                stack.enter_context(patch.object(module, 'open', wrap('open', real_open), create=True))
                for port, name in (('scan_policy', '_path_access_allowed'),
                                   ('scan_filter', '_filter_project_scan_entries')):
                    function = namespace.get(name)
                    if callable(function):
                        trace['bindings'][port] = _binding(function)
                        stack.enter_context(patch.object(module, name, wrap(port, function)))
        for port, name in names.items():
            stack.enter_context(patch.object(librarian, name, wrap(port, originals[port])))
        yield trace


def default_ask_failure(trace, answer):
    """Keep the complete synthetic answer instead of pytest's abbreviated comparison."""
    return json.dumps({'default_ask_diagnostics': trace, 'answer': answer},
                      ensure_ascii=True, indent=2)
