from python.kernel.module_spec import ModuleSpec
from .app import call

MODULE = ModuleSpec(id='modeling.workspace', provides_tools=('modeling_workspace',),
    requires=('modeling.editor','publication.files'),
    requires_ports=('modeling_core','modeling_store','modeling_manual','modeling_scene','file_publication','file_plan_funnel'),
    capabilities=('modeling.workspace',), entrypoints={'call':call}, corpus='corpus')
