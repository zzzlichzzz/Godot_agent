from python.kernel.module_spec import ModuleSpec
from .service import build_skill
from .app import call

MODULE = ModuleSpec(id='modeling.skill', version='1.0.0',
    requires=('modeling.editor',), internal_services=('modeling.skill',),
    provides_tools=('modeling_skill',),requires_ports=('modeling_skill',),
    entrypoints={'call':call},port_factories={'modeling_skill': build_skill})
