"""Separate native graphics authority and private recovery; shared proven adapters."""
import os
from python.substrate.editor.modeling_manual import ModelingManual
from python.substrate.store.modeling_store import ModelingStore
from python.substrate.store.modeling_drafts import ModelingDraftStore
from python.substrate.store.modeling_links import ModelingLinks
from python.substrate.editor.modeling_ai import ModelingAIAuthority


def install(fs, ports):
    if {'graphics_manual', 'graphics_store'}.intersection(ports):
        raise ValueError('graphics platform port conflict')
    state = os.path.dirname(ports['journal'].state_dir)
    ports.update(graphics_manual=ModelingManual(fs.project_root, feature='graphics', label='Графика'),
        graphics_store=ModelingStore(state, fs.project_root, namespace='graphics'))
    ports.update(graphics_drafts=ModelingDraftStore(ports['graphics_store']),
        graphics_links=ModelingLinks(ports['graphics_store'],max_calls=32),
        graphics_ai_authority=ModelingAIAuthority(feature='graphics',seconds=300))
