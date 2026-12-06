"""Project replays must not leave cached modules from a discarded generation."""
from contextlib import nullcontext
from importlib import import_module
import sys

import pytest

from tests.py.chat_k1.isolation import isolated_chat_native_generation
from tests.py.project.observations import ROOT, references


class ReplayInterrupted(Exception):
    pass


@pytest.mark.parametrize('interrupted', [False, True])
def test_project_reference_restores_existing_package_children(tmp_path, interrupted):
    bindings = import_module('python.substrate.llm.runtime_bindings')
    bindings.register()
    project = import_module('python.substrate.project')
    llm = import_module('python.substrate.llm')
    tools = import_module('python.substrate.project.project_tools')
    settings = import_module('python.substrate.project.project_settings_actions')
    aliases = {name: sys.modules[name] for name, _ in bindings.BINDINGS}
    parent = sys.modules['minilich']

    with pytest.raises(ReplayInterrupted) if interrupted else nullcontext():
        with references(tmp_path / 'reference') as replay:
            assert replay['project_tools'] is not tools
            assert replay['project_settings_actions'] is not settings
            if interrupted:
                raise ReplayInterrupted()

    assert project.project_tools is tools
    assert project.project_settings_actions is settings
    assert llm.runtime_bindings is bindings
    assert sys.modules['minilich'] is parent
    assert all(sys.modules[name] is value for name, value in aliases.items())
    bindings.register()


def test_cold_project_reference_cannot_leave_a_foreign_registration_owner(tmp_path):
    project = import_module('python.substrate.project')
    llm = import_module('python.substrate.llm')
    context = import_module('python.substrate.context')
    assert 'runtime_bindings' not in vars(llm)
    assert 'runtime_parent' not in vars(context)

    with references(tmp_path / 'first'):
        pass

    # This from-import can otherwise reuse a discarded binding which owns an
    # obsolete minilich parent, although sys.modules has already been restored.
    from python.substrate.llm import runtime_bindings as current
    current.register()
    with references(tmp_path / 'second'):
        pass
    assert llm.runtime_bindings is current
    assert context.runtime_parent is sys.modules['python.substrate.context.runtime_parent']
    assert project.project_tools is sys.modules['python.substrate.project.project_tools']


def test_push_keeps_project_reference_and_conflict_regressions():
    quick = (ROOT / '.github/workflows/verification.yml').read_text('utf-8').split('  full-linux:', 1)[0]
    assert '--test tests/py/project/test_reference_scope.py\n' in quick
    assert '--test tests/py/project/test_project_tools_binding.py\n' in quick
