"""Capture the packaged-launch overlay without replacing historical source facts."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

from tools.capture_native_semantics import REFERENCE_COMMIT, REFERENCE_PATH, load_reference, extract


ROOT = Path(__file__).resolve().parents[1]
BASE = '6c2ad1dfc7fb3a21e0e0fdfcfaba2ccaf5ba7e37'
BASE_PINS = {
    'editor/native/agent_panel_part3.gd': [63240, '44e228b496db20e7ab78c67aafa9bb17955737171a5232aae1b3ae415d5a313c'],
    'editor/native/agent_server_link.gd': [30785, '4e3a23cf2af7facee943dd5465f3d8de458f7c5387357168d59218b267cecb96'],
    'editor/native/agent_navigation_link.gd': [4755, 'a18e2ea2dcc281c29b471e49e3717d84f8b4eb5b725a22113b9a58d32ec98631'],
}
PATHS = tuple(BASE_PINS)
ADDED = 'editor/native/agent_server_launch.gd'


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def capture(read_git, read_current):
    scene = json.loads((ROOT/'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes())
    pin = scene['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_git(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    revisions, facts = {}, []
    for path in PATHS:
        before, after = read_git(BASE, path), read_current(path)
        if identity(before) != BASE_PINS[path]:
            raise ValueError('Launch-overlay baseline differs from frozen pin: ' + path)
        a, b = before.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True)
        reverse = [[j1, j2, ''.join(a[i1:i2])] for tag, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
        revisions[path] = {'before': BASE_PINS[path], 'after': identity(after),
            'reverse': reverse, 'before_commit': BASE}
        facts.append(extract(native, path, after, ()))
    facts.append(extract(native, ADDED, read_current(ADDED), ()))
    manifest = {'schema_version': 1, 'before_commit': BASE,
        'reference': {'commit': REFERENCE_COMMIT, 'path': REFERENCE_PATH, **pin},
        'capture': 'tools/capture_server_launch_inputs.py; frozen independent native extractor',
        'script_facts': facts}
    return revisions, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    read_git = lambda commit, path: subprocess.check_output(['git', 'show', commit+':'+path], cwd=ROOT)
    revisions, manifest = capture(read_git, lambda path: (ROOT/path).read_bytes())
    out = args.output
    for name, value in (('server_launch_revision.json', revisions),
                        ('server_launch_script_facts/manifest.json', manifest)):
        target = out/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print(f'Captured {len(revisions)} reversible launch sources and {len(manifest["script_facts"])} current facts')


if __name__ == '__main__':
    main()
