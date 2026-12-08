from python.kernel.module_spec import ModuleSpec
from .app import call
from .tools import TOOLS

MODULE = ModuleSpec(id='modeling.ai', version='1.0.0',
    provides_tools=tuple(tool.name for tool in TOOLS),
    requires=('modeling.editor','modeling.sessions','modeling.workspace'),
    requires_ports=('modeling_core','modeling_sessions','modeling_store','modeling_drafts','modeling_ai_authority','modeling_completion'),
    capabilities=('modeling.ai',), entrypoints={'call':call})
