from python.kernel.module_spec import ModuleSpec
from .api import ModelSafety

MODULE = ModuleSpec(
    id='modeling.safety', requires=('modeling.editor',),
    description='Bounded conditional geometry/depth/declared-hinge qualification.',
    internal_services=('modeling.safety',),
    port_factories={'modeling_safety': lambda _fs: ModelSafety()}, corpus='corpus',
)
