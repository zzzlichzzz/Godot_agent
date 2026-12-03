"""Failure evidence for the unchanged genuine default-composition ask boundary."""
from contextlib import contextmanager
from importlib import import_module
import sys
from types import FunctionType, ModuleType, SimpleNamespace

import pytest

from tests.py.context.ask_composition import headless_agent, headless_ports, isolated_activation
from tests.py.context.default_ask_diagnostics import capture_default_ask, default_ask_failure
from tests.py.context.observations import references, setup, state


@contextmanager
def public_composition(tmp_path):
    with isolated_activation():
        sandbox = tmp_path / 'ask'
        project = setup(sandbox)
        with references(sandbox) as subjects:
            profile, addon = sandbox / 'profile', sandbox / 'cache-addon'
            ports = headless_ports(project, profile, addon)
            agent = headless_agent(project, profile, ports)
            yield agent, subjects, sandbox, project, profile, ports['librarian']


@pytest.mark.parametrize('mode', ['search_error', 'search_empty', 'fragments_empty'])
def test_default_composition_failure_retains_real_layer_evidence(tmp_path, monkeypatch, mode):
    reference = import_module('python.modules.context.ask.tests.test_public')
    with public_composition(tmp_path) as public:
        _agent, subjects, sandbox, project, _profile, _adapter = public
        lib = subjects['lib']
        before = state(project, sandbox)
        if mode == 'search_error':
            def fail_search(*args, **kwargs):
                raise FileNotFoundError('diagnostic_search_failure')
            monkeypatch.setattr(lib, 'search_project_text', fail_search)
            expected = 'diagnostic_search_failure'
        elif mode == 'search_empty':
            monkeypatch.setattr(lib, 'search_project_text', lambda *a, **kw: ([], False))
            expected = '"rows": 0'
        else:
            monkeypatch.setattr(lib, '_fragments', lambda *a, **kw: [])
            expected = '"lines": 0'
        names = ('search_project_text', '_fragments', 'can_read_project_path')
        bindings = tuple(getattr(lib, name) for name in names)
        with pytest.raises(AssertionError) as failure:
            reference.test_real_default_composition_registers_ask_and_returns_map_fragments(public)
        assert expected in str(failure.value)
        assert 'default_ask_diagnostics' in str(failure.value)
        assert 'MAP (most relevant files, best first):' in str(failure.value)
        assert tuple(getattr(lib, name) for name in names) == bindings
        assert state(project, sandbox) == before


def test_genuine_trace_preserves_answer_io_bindings_and_unrelated_module_state(tmp_path, monkeypatch):
    with public_composition(tmp_path) as public:
        _agent, subjects, sandbox, project, _profile, _adapter = public
        lib = subjects['lib']
        agent = headless_agent(project, sandbox / 'real-default-profile')
        request = {'query': 'take_damage', 'budget_chars': 6000}
        before = state(project, sandbox)
        baseline = agent.call('ask', request)
        assert baseline['ok'] and 'FRAGMENTS (verbatim matches):' in baseline['result']
        names = ('search_project_text', '_fragments', 'can_read_project_path')
        bindings = tuple(getattr(lib, name) for name in names)
        search = lib.search_project_text
        module = sys.modules[search.__module__]
        assert vars(module) is search.__globals__
        absent = object()
        previous_open = vars(module).get('open', absent)
        previous_policy = module.can_read_project_path
        scan_names = ('_path_access_allowed', '_filter_project_scan_entries')
        scan_bindings = tuple(getattr(module, name) for name in scan_names)
        marker = object()
        with capture_default_ask(lib) as trace:
            monkeypatch.setattr(module, '_default_ask_unrelated_probe', marker, raising=False)
            actual = agent.call('ask', request)
        assert actual == baseline
        assert trace['search_globals_registered'] is True
        assert any(call['port'] == 'fragments' and call['lines'] > 0 for call in trace['calls'])
        assert any(call['port'] == 'search' and call['rows'] > 0 for call in trace['calls'])
        assert any(call['port'] == 'open' and call['result_type'] == 'TextIOWrapper' for call in trace['calls'])
        assert any(call['port'] == 'scan_policy' and call['allowed'] is True for call in trace['calls'])
        assert any(call['port'] == 'scan_filter' and call['files_after'] > 0 for call in trace['calls'])
        assert tuple(getattr(lib, name) for name in names) == bindings
        assert vars(module).get('open', absent) is previous_open
        assert module.can_read_project_path is previous_policy
        assert tuple(getattr(module, name) for name in scan_names) == scan_bindings
        assert module._default_ask_unrelated_probe is marker
        assert state(project, sandbox) == before


def unit_librarian(function):
    """Explicit unit port, not genuine provider or filesystem acceptance."""
    return SimpleNamespace(_fragments=function, search_project_text=function,
                           can_read_project_path=function)


def test_unregistered_search_globals_are_reported_without_patching_another_module(monkeypatch):
    name = 'python.substrate.project.project_tools'
    registered = ModuleType(name)
    registered.open = object()
    registered._path_access_allowed = object()
    registered._filter_project_scan_entries = object()
    before = vars(registered).copy()
    monkeypatch.setitem(sys.modules, name, registered)
    def template(*args, **kwargs):
        return None
    stale = FunctionType(template.__code__, {'__name__': name})
    lib = unit_librarian(stale)
    with capture_default_ask(lib) as trace:
        assert lib.search_project_text('synthetic-root', 'synthetic-query') is None
    assert trace['search_globals_registered'] is False
    assert vars(registered) == before
    assert all(getattr(lib, attr) is stale for attr in vars(lib))


@pytest.mark.parametrize('limit', [0, -1, 257, True, 1.0, None])
def test_invalid_event_limits_do_not_install_wrappers(limit):
    function = lambda *args, **kwargs: None
    lib = unit_librarian(function)
    before = vars(lib).copy()
    with pytest.raises(ValueError, match='invalid diagnostic event limit'):
        with capture_default_ask(lib, limit=limit):
            pytest.fail('invalid limit was accepted')
    assert vars(lib) == before


def test_event_limit_never_limits_genuine_delegation_or_changes_return_identity():
    calls, result = [], ([], False)
    root, query, option = object(), object(), object()
    def search(*args, **kwargs):
        calls.append((args, kwargs))
        return result
    lib = unit_librarian(search)
    with capture_default_ask(lib, limit=2) as trace:
        for _ in range(5):
            assert lib.search_project_text(root, query, opaque=option) is result
    assert len(calls) == 5
    assert all(args == (root, query) and kwargs['opaque'] is option for args, kwargs in calls)
    assert len(trace['calls']) == 2 and trace['dropped_events'] == 3
    assert all(call['rows'] == 0 and call['truncated'] is False for call in trace['calls'])
    assert all(getattr(lib, name) is search for name in vars(lib))


@pytest.mark.parametrize('error_type', [OSError, RuntimeError, KeyboardInterrupt])
def test_delegate_exception_identity_and_binding_restoration(error_type):
    error = error_type('controlled diagnostic delegation failure')
    def fail(*args, **kwargs):
        raise error
    lib = unit_librarian(fail)
    with pytest.raises(error_type) as caught:
        with capture_default_ask(lib) as trace:
            lib.search_project_text('synthetic-root', 'synthetic-query')
    assert caught.value is error
    assert all(getattr(lib, name) is fail for name in vars(lib))
    if isinstance(error, Exception):
        assert trace['calls'][0]['error_type'] == error_type.__name__
        assert trace['calls'][0]['error'] == str(error)


def test_failure_message_preserves_complete_synthetic_answer_and_trace():
    import json
    answer = {'ok': True, 'result': 'MAP\n' + '\u0416' * 12000 + '\ncomplete-tail'}
    trace = {'calls': [{'port': 'search', 'rows': 0}], 'dropped_events': 0}
    encoded = default_ask_failure(trace, answer)
    assert json.loads(encoded) == {'default_ask_diagnostics': trace, 'answer': answer}
    assert 'complete-tail' in encoded and '\u2026' not in encoded
