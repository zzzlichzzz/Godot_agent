"""Preserve pinned native grep calls while transporting only observer root metadata."""
import ast
import copy
import hashlib
from pathlib import Path

import pytest


@pytest.mark.parametrize('separator', ['/', '\\'])
def test_pinned_native_grep_forwards_root_and_trace_transport_is_reversible(separator):
    from tests.py.python_maintenance import before_maintenance
    source = Path(__file__).resolve().parents[3] / 'python/substrate/context/librarian.py'
    raw = before_maintenance('python/substrate/context/librarian.py', source.read_bytes())
    assert (len(raw), hashlib.sha256(raw).hexdigest()) == (
        97676, '340b5dd2be96ebc4fd2e920889b275f66d9f70e4e1284bc11676db6a96551ad9')
    function = next(node for node in ast.parse(raw.decode('utf-8')).body
                    if isinstance(node, ast.FunctionDef) and node.name == '_grep_token')
    calls = []
    def search(*args, **kwargs):
        calls.append({'args': list(args), 'kwargs': kwargs})
        return [], False
    scope = {'search_project_text': search, 'FRAG_POOL': 12}
    exec(compile(ast.Module(body=[function], type_ignores=[]), '<pinned-native-grep>', 'exec'), scope)
    root = '/capture' + separator + 'project'
    query = 'literal /capture/project and /capture\\project'
    assert scope['_grep_token'](root, query, set(), [], 3) == 0
    expected = {'args': [root, query], 'kwargs': {
        'max_results': 12, 'context_lines': 1, 'case_insensitive': False,
        'allow_addons': False, 'allow_self_edit': False, 'addon_dir': None}}
    assert calls == [expected]
    from tests.py.context.index_capture import transport_search_call
    before = copy.deepcopy(calls)
    captured = transport_search_call(calls[0]['args'], calls[0]['kwargs'], '/capture', separator=separator)
    assert captured == dict(expected, args=['/capture\\project', query])
    restored = transport_search_call(captured['args'], captured['kwargs'], '/capture',
                                     separator='\\', target_separator=separator)
    assert restored == expected and calls == before


@pytest.mark.parametrize('root', ['/outside/project', '/capture/project/child'])
def test_search_trace_refuses_foreign_or_nested_roots(root):
    from tests.py.context.index_capture import transport_search_call
    with pytest.raises(ValueError, match='root'):
        transport_search_call([root, 'query'], {}, '/capture', separator='/')


@pytest.mark.parametrize('args,kwargs', [(None, {}), ([], {}), (['/capture/project', 'q', 'extra'], {}),
                                       (['/capture/project', 'q'], [])])
def test_search_trace_refuses_an_unexpected_call_shape(args, kwargs):
    from tests.py.context.index_capture import transport_search_call
    with pytest.raises(ValueError, match='metadata'):
        transport_search_call(args, kwargs, '/capture', separator='/')


def test_search_trace_keeps_pattern_query_and_kwargs_payload_unchanged():
    from tests.py.context.index_capture import transport_search_call
    args = ['/capture/project', None]
    kwargs = {'needles': ['/capture/project', '/capture\\project'], 'max_results': 2}
    original = copy.deepcopy((args, kwargs))
    assert transport_search_call(args, kwargs, '/capture', separator='/') == {
        'args': ['/capture\\project', None], 'kwargs': kwargs}
    assert (args, kwargs) == original


def test_push_requires_independent_search_trace_capture_regressions():
    quick = (Path(__file__).resolve().parents[3] / '.github/workflows/verification.yml').read_text('utf-8').split('  full-linux:', 1)[0]
    assert '--test tests/py/context/test_search_trace_capture.py' in quick


def test_grep_budget_observer_keeps_native_call_input_and_transports_only_trace(monkeypatch, tmp_path):
    from pathlib import PurePosixPath
    from tests.py.context import edge_operations
    from tests.py.context.index_capture import transport_search_call
    from tests.py.context.observations import references
    seen = []
    def transport(args, kwargs, sandbox):
        seen.append(copy.deepcopy({'args': list(args), 'kwargs': kwargs}))
        return transport_search_call(args, kwargs, sandbox, separator='/')
    monkeypatch.setattr(edge_operations, 'transport_search_call', transport)
    with references(tmp_path) as subjects:
        value = edge_operations.run(subjects, PurePosixPath('/capture/project'),
                                    PurePosixPath('/capture'), {'mode': 'grep-budgets', 'query': 'inventory'})
    assert seen and len(value['calls']) == len(seen)
    for original, captured in zip(seen, value['calls']):
        assert original['args'][0] == '/capture/project'
        assert captured == dict(original, args=['/capture\\project', original['args'][1]])
    assert value['fragments'] == [] and value['patterns'] == {}
