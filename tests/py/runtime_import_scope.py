"""Keep temporary native imports out of the next observer's package cache."""
from contextlib import contextmanager
import sys
from types import ModuleType
from unittest.mock import patch


def _children(package):
    return {key: value for key, value in vars(package).items()
            if isinstance(value, ModuleType) and
            (value.__name__ in ('python.substrate', 'minilich') or
             value.__name__.startswith(('python.substrate.', 'minilich.')))}


@contextmanager
def runtime_import_scope():
    # `from package import child` can reuse a module discarded by patch.dict.
    saved = {module: _children(module) for name, module in list(sys.modules.items())
             if isinstance(module, ModuleType) and
             (name in ('python', 'python.substrate', 'minilich') or
               (name.startswith('python.substrate.') and '__path__' in vars(module)))}
    for package, children in saved.items():
        for key in children:
            vars(package).pop(key, None)
    try:
        with patch.dict(sys.modules):
            yield
    finally:
        for package, children in saved.items():
            for key in _children(package).keys() - children.keys():
                vars(package).pop(key)
            vars(package).update(children)
