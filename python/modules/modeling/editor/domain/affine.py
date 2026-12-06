"""Compatibility import for the shared pure modeling affine primitives."""
from python.modules.modeling.shared import affine as _shared


def __getattr__(name):
    return getattr(_shared, name)
