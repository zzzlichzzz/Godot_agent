"""Separate animation workspace authority and private namespace."""
import os
from python.substrate.editor.modeling_manual import ModelingManual
from python.substrate.store.modeling_store import ModelingStore
from python.substrate.store.modeling_drafts import ModelingDraftStore
from python.substrate.store.modeling_links import ModelingLinks
from python.substrate.editor.modeling_ai import ModelingAIAuthority


def install(fs, ports):
    names = ('animation_manual', 'animation_store', 'animation_drafts', 'animation_links', 'animation_ai_authority')
    if any(name in ports for name in names):
        raise ValueError('animation platform port conflict')
    state = os.path.dirname(ports['journal'].state_dir)
    store = ModelingStore(state, fs.project_root, namespace='graphics_animation')
    ports.update(animation_manual=ModelingManual(fs.project_root, feature='graphics_animation', label='Анимация'),
        animation_store=store, animation_drafts=ModelingDraftStore(store), animation_links=ModelingLinks(store, max_calls=32),
        animation_ai_authority=ModelingAIAuthority(feature='graphics_animation', seconds=300))
