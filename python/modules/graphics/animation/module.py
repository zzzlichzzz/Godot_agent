from python.kernel.module_spec import ModuleSpec
from .app import call
from .tools import TOOLS

MODULE = ModuleSpec(id='graphics.animation', description='Bounded native pixel animation timeline and playback',
    version='0.1.0', provides_tools=('graphics_animation', 'graphics_animation_ai'),
    requires_ports=('animation_store', 'animation_manual', 'animation_drafts', 'animation_links', 'animation_ai_authority', 'file_publication'),
    requires=('publication.files',), capabilities=('graphics.animation',), entrypoints={'call': call},
    corpus='live')
