"""Run editor probes as ordinary temporary plugins, never a second SceneTree via --script."""
from pathlib import Path
import shutil


def enable_probe(project):
    project = Path(project)
    folder = project/'addons/acceptance_probe'
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(project/'probe.gd', folder/'probe.gd')
    (folder/'plugin.cfg').write_text('[plugin]\nname="Isolated acceptance probe"\n'
        'description="Temporary test only"\nauthor="Godot Agent tests"\nversion="1"\nscript="probe.gd"\n', encoding='utf-8')
    with (project/'project.godot').open('a', encoding='utf-8') as config:
        config.write('\n[editor_plugins]\nenabled=PackedStringArray("res://addons/acceptance_probe/plugin.cfg")\n')
