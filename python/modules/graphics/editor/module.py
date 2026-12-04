from python.kernel.module_spec import ModuleSpec
from .app import call

MODULE = ModuleSpec(id='graphics.editor', description='Pixel artwork and native texture workspace',
    provides_tools=('graphics_workspace','graphics_skill','graphics_ai'),
    requires_ports=('graphics_store', 'graphics_manual', 'file_publication', 'graphics_drafts', 'graphics_ai_authority', 'graphics_links'),
    requires=('publication.files',),
    capabilities=('graphics.editor',), entrypoints={'call': call}, corpus='corpus')
