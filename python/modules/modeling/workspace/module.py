from python.kernel.module_spec import ModuleSpec
from .app import call
from .completion import build_completion

MODULE = ModuleSpec(id='modeling.workspace', provides_tools=('modeling_workspace',),
    requires=('modeling.editor','modeling.sessions','modeling.compiler','modeling.safety','publication.files'),
    requires_ports=('modeling_core','modeling_sessions','modeling_store','modeling_drafts','modeling_ai_authority',
                    'modeling_manual','modeling_scene','modeling_compiler','modeling_safety','modeling_links',
                    'file_publication','file_plan_funnel'),
    internal_services=('modeling.completion',),
    port_factories={'modeling_completion':build_completion},
    capabilities=('modeling.workspace',), entrypoints={'call':call}, corpus='corpus')
