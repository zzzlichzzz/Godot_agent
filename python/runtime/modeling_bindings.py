"""Bind private modeling platform ports; isolate failure from unrelated modules."""
import os
from python.substrate.editor.modeling_manual import ModelingManual
from python.substrate.store.modeling_store import ModelingStore
from python.substrate.engine.modeling_scene import ModelingScene


def install(fs, ports):
    names = {'modeling_manual', 'modeling_store', 'modeling_scene'}
    root = fs.project_root
    state = os.path.dirname(ports['journal'].state_dir)
    manual, store = ModelingManual(root), ModelingStore(state, root)
    scene = ModelingScene()
    if names.intersection(ports):
        raise ValueError('modeling platform port conflict')
    ports.update(modeling_manual=manual, modeling_store=store, modeling_scene=scene)
