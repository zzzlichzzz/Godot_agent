from python.kernel.module_spec import ModuleSpec
from .api import ModelCompiler

MODULE = ModuleSpec(
    id='modeling.compiler', requires=('modeling.editor',),
    description='Opt-in static-group export compilation; source and movable frames stay independent.',
    internal_services=('modeling.compiler',),
    port_factories={'modeling_compiler':lambda _fs:ModelCompiler()}, corpus='corpus',
)
