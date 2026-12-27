"""A replay must leave both ways of importing the runtime in agreement."""
import ast
from contextlib import nullcontext
from importlib import import_module
from pathlib import Path
import sys
from types import ModuleType

import pytest

from tests.py.engine_cache.observations import references as engine_replay
from tests.py.llm.api_cases import references as api_replay
from tests.py.runtime_import_scope import runtime_import_scope


def test_scope_drops_orphaned_package_child_before_fromlist_import():
    llm = import_module('python.substrate.llm')
    before = dict(sys.modules)
    original = vars(llm).get('runtime_bindings')
    with runtime_import_scope():
        previous = import_module('python.substrate.llm.runtime_bindings')
        sys.modules.pop('python.substrate.llm.runtime_bindings')
        assert llm.runtime_bindings is previous

        with runtime_import_scope():
            assert 'runtime_bindings' not in vars(llm)
            from python.substrate.llm import runtime_bindings
            assert isinstance(runtime_bindings, ModuleType)
            assert runtime_bindings is sys.modules['python.substrate.llm.runtime_bindings']

    assert sys.modules == before
    assert vars(llm).get('runtime_bindings') is original


@pytest.mark.parametrize('replay', [engine_replay, api_replay], ids=['engine', 'api'])
@pytest.mark.parametrize('registered', [False, True])
@pytest.mark.parametrize('interrupted', [False, True])
def test_replay_preserves_next_native_registration(tmp_path, replay, registered, interrupted):
    with runtime_import_scope():
        source = Path(__file__).resolve().parents[3] / 'python/substrate/llm/runtime_bindings.py'
        tree = ast.parse(source.read_text(encoding='utf-8'))
        binding_rows = next(ast.literal_eval(node.value) for node in tree.body
                            if isinstance(node, ast.Assign) and
                            any(isinstance(target, ast.Name) and target.id == 'BINDINGS'
                                for target in node.targets))
        managed = {row[0] for row in binding_rows} | {'minilich', 'python.substrate.llm.runtime_bindings',
                                                        'python.substrate.context.runtime_parent'}
        for name in tuple(sys.modules):
            if name in managed or name.startswith(('minilich.', 'python.substrate.')):
                sys.modules.pop(name, None)

        llm = import_module('python.substrate.llm')
        context = import_module('python.substrate.context')
        if registered:
            import_module('python.substrate.llm.runtime_bindings').register()
        before = dict(sys.modules)
        with pytest.raises(KeyboardInterrupt) if interrupted else nullcontext():
            with replay(tmp_path / 'replay'):
                assert llm.runtime_bindings is sys.modules['python.substrate.llm.runtime_bindings']
                assert sys.modules['minilich'] is import_module('python.substrate.context.runtime_parent')._PARENT
                if interrupted:
                    raise KeyboardInterrupt()

        assert sys.modules == before
        assert vars(llm).get('runtime_bindings') is before.get('python.substrate.llm.runtime_bindings')
        assert vars(context).get('runtime_parent') is before.get('python.substrate.context.runtime_parent')
        from python.substrate.llm import runtime_bindings
        runtime_bindings.register()
        assert import_module('python.substrate.llm.runtime_bindings') is runtime_bindings
        assert sys.modules['minilich'] is import_module('python.substrate.context.runtime_parent')._PARENT
