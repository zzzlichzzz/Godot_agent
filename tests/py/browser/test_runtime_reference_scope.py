"""Browser replays must restore discarded binding generations on packages."""
from contextlib import nullcontext
from importlib import import_module
import sys

import pytest

from tests.py.browser import runtime_cases as runtime
from tests.py.chat_k1.isolation import isolated_chat_native_generation
from tests.py.project.observations import references as project_references


class ReplayInterrupted(Exception):
    pass


@pytest.mark.parametrize('state', ['cold', 'packages', 'registered'])
@pytest.mark.parametrize('interrupted', [False, True])
def test_browser_replay_restores_package_children_and_registration(state, interrupted):
    substrate = import_module('python.substrate')
    if state != 'cold':
        import_module('python.substrate.llm')
        import_module('python.substrate.context')
    if state == 'registered':
        import_module('python.substrate.llm.runtime_bindings').register()
    before = dict(sys.modules)
    packages = [(substrate, ('llm', 'context', 'project', 'editing'))]
    for name, children in [('python.substrate.llm', ('runtime_bindings',)),
                           ('python.substrate.context', ('runtime_parent', 'ml_data', 'ml_project_index'))]:
        if name in before:
            packages.append((before[name], children))
    cached = [(module, {name: vars(module).get(name) for name in children})
              for module, children in packages]

    with pytest.raises(ReplayInterrupted) if interrupted else nullcontext():
        with runtime.references() as replay:
            assert replay['parser_base'] is sys.modules['parser_base']
            binding = sys.modules['python.substrate.llm.runtime_bindings']
            binding.register()
            assert sys.modules['minilich'] is binding.bind_parent.__globals__['_PARENT']
            if interrupted:
                raise ReplayInterrupted()

    assert set(sys.modules) == set(before)
    assert all(sys.modules[name] is value for name, value in before.items())
    for module, children in cached:
        assert {name: vars(module).get(name) for name in children} == children
    if state == 'registered':
        before['python.substrate.llm.runtime_bindings'].register()
        assert sys.modules['minilich'] is before['minilich']


def test_browser_replay_then_cached_registration_cannot_break_project_replay(tmp_path):
    # The browser-owner fixture imports this package before entering its replay.
    import_module('python.substrate.llm.browser.facade')
    with runtime.references():
        pass
    from python.substrate.llm import runtime_bindings
    runtime_bindings.register()
    with project_references(tmp_path / 'project-replay'):
        pass
    assert runtime_bindings is sys.modules['python.substrate.llm.runtime_bindings']
    assert sys.modules['minilich'] is sys.modules['python.substrate.context.runtime_parent']._PARENT


def test_push_keeps_browser_reference_isolation_regression():
    quick = (runtime.ROOT / '.github/workflows/verification.yml').read_text('utf-8').split('  full-linux:', 1)[0]
    assert '--test tests/py/browser/test_runtime_reference_scope.py\n' in quick
    assert '--test tests/py/browser/test_browser_runtime_owner.py\n' in quick
