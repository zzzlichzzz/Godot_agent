"""A1 reference scopes restore imported package children as well as sys.modules."""
from importlib import import_module
from types import ModuleType
import sys

from .observations import subjects


def _children(package):
    return {key: value for key, value in vars(package).items()
            if isinstance(value, ModuleType)
            and (value.__name__ == 'python.substrate'
                 or value.__name__.startswith('python.substrate.')
                 or value.__name__ == 'minilich'
                 or value.__name__.startswith('minilich.'))}


def test_subjects_restores_cached_package_children(tmp_path):
    sandbox = tmp_path/'scope'
    sandbox.mkdir()
    import_module('python.substrate')
    import_module('python.substrate.llm')

    saved_modules = dict(sys.modules)
    packages = {module for module in set(saved_modules.values())
                if isinstance(module, ModuleType)
                and (module.__name__ == 'python'
                     or module.__name__.startswith('python.substrate'))}
    saved_children = {package: _children(package) for package in packages}

    with subjects(sandbox):
        assert sys.modules['minilich'].ml_project_index is sys.modules['minilich.ml_project_index']

    assert sys.modules == saved_modules
    assert {package: _children(package) for package in packages} == saved_children
