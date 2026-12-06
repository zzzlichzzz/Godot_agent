"""Reference replay must restore package caches as well as module aliases."""
from contextlib import nullcontext
from importlib import import_module
import sys

import pytest

from tests.py.chat_k1.isolation import isolated_chat_native_generation
from tests.py.context.observations import ROOT, references


class ReplayInterrupted(Exception):
    pass


@pytest.mark.parametrize('interrupted', [False, True])
def test_reference_scope_restores_cached_children_and_binding_ownership(tmp_path, interrupted):
    bindings = import_module('python.substrate.llm.runtime_bindings')
    bindings.register()
    context = import_module('python.substrate.context')
    parent = import_module('python.substrate.context.runtime_parent')
    data = import_module('python.substrate.context.ml_data')
    index = import_module('python.substrate.context.ml_project_index')
    aliases = {name: sys.modules[name] for name, _ in bindings.BINDINGS}
    mini = sys.modules['minilich']

    with pytest.raises(ReplayInterrupted) if interrupted else nullcontext():
        with references(tmp_path / 'reference') as replay:
            assert replay['data'] is not data and replay['index'] is not index
            assert sys.modules['python.substrate.llm.runtime_bindings'] is not bindings
            if interrupted:
                raise ReplayInterrupted()

    from python.substrate.llm import runtime_bindings as restored
    assert restored is bindings
    assert context.runtime_parent is parent
    assert context.ml_data is data and context.ml_project_index is index
    assert sys.modules['minilich'] is mini
    assert mini.ml_data is data and mini.ml_project_index is index
    assert all(sys.modules[name] is module for name, module in aliases.items())
    restored.register()
    assert all(sys.modules[name] is module for name, module in aliases.items())


def test_reference_scope_removes_new_cached_children_when_registration_was_absent(tmp_path):
    context = import_module('python.substrate.context')
    llm = import_module('python.substrate.llm')
    assert 'runtime_parent' not in vars(context) and 'runtime_bindings' not in vars(llm)
    assert 'minilich' not in sys.modules
    with references(tmp_path / 'reference'):
        assert 'runtime_parent' in vars(context) and 'runtime_bindings' in vars(llm)
    assert 'runtime_parent' not in vars(context) and 'runtime_bindings' not in vars(llm)
    assert 'minilich' not in sys.modules
    bindings = import_module('python.substrate.llm.runtime_bindings')
    bindings.register()


@pytest.mark.parametrize('interrupted', [False, True])
def test_cold_reference_removes_new_substrate_package_caches(tmp_path, interrupted):
    substrate = import_module('python.substrate')
    names = ('llm', 'context', 'project', 'editing', 'refactor')
    before = {name: vars(substrate).get(name) for name in names}
    assert 'python.substrate.llm' not in sys.modules
    assert 'python.substrate.context' not in sys.modules

    with pytest.raises(ReplayInterrupted) if interrupted else nullcontext():
        with references(tmp_path / 'reference'):
            assert substrate.llm is sys.modules['python.substrate.llm']
            assert substrate.context is sys.modules['python.substrate.context']
            if interrupted:
                raise ReplayInterrupted()

    assert {name: vars(substrate).get(name) for name in names} == before
    assert 'python.substrate.llm' not in sys.modules
    assert 'python.substrate.context' not in sys.modules
    assert 'minilich' not in sys.modules
    # A later ordinary registration must import one coherent generation.
    bindings = import_module('python.substrate.llm.runtime_bindings')
    bindings.register()
    assert substrate.llm.runtime_bindings is bindings
    assert substrate.context.runtime_parent is sys.modules['python.substrate.context.runtime_parent']


def test_push_keeps_cold_context_reference_regressions():
    quick = (ROOT / '.github/workflows/verification.yml').read_text('utf-8').split('  full-linux:', 1)[0]
    assert '--test tests/py/context/test_reference_scope.py\n' in quick
