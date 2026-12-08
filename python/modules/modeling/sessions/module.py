from python.kernel.module_spec import ModuleSpec
from .app import build_sessions

MODULE = ModuleSpec(id='modeling.sessions', version='0.1.0',
    description='Pure revision, history, replay and checked checkpoint state for Modeling.',
    requires=('modeling.editor',), requires_ports=('modeling_core',),
    contributes_to=('modeling_workspace',), internal_services=('modeling.sessions',),
    port_factories={'modeling_sessions':build_sessions})
