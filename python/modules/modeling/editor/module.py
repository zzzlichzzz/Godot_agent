"""Shared modeling editor core, available without Godot or a provider."""
from python.kernel.module_spec import ModuleSpec
from .app import build_core

MODULE = ModuleSpec(
    id='modeling.editor',
    description='Bounded parametric documents, affine geometry, atomic operations and isolated scopes.',
    version='0.1.0',
    internal_services=('modeling.core',),
    port_factories={'modeling_core':build_core},
    corpus='corpus',
)
