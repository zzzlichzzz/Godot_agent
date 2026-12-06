"""Add exact release-workflow source proofs without replacing historical goldens."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

from tools.capture_native_semantics import REFERENCE_COMMIT, REFERENCE_PATH, extract, load_reference
from tools.capture_responsiveness_inputs import pinned_sources


ROOT = Path(__file__).resolve().parents[1]
BASE = '1191f893685708db0c8d7ec7f9deab0b3403f2bd'
BASE_PINS = {
    'editor/core/structural_overlay.gd': [2499, 'cb381ebd6056013833bbe23734eb13b9aa9de5212bcf19bb62f49a44d021a6f1'],
    'editor/native/agent_panel_part2.gd': [67007, 'c2c5df4066b188f6f4cecbae5678fff688d7b16f4aa5eeb6673abdf71b9bd587'],
}
ADDED = 'editor/core/scene_property_adapter.gd'


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def capture(read_git, read_current):
    manifest = json.loads((ROOT/'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes())
    pin = manifest['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_git(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    historical = pinned_sources()
    revisions, facts = {}, []
    for path, expected in BASE_PINS.items():
        before, after = read_git(BASE, path), read_current(path)
        if historical[path] != expected or identity(before) != expected:
            raise ValueError('Release-workflow baseline differs from preserved pin: '+path)
        a, b = before.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True)
        reverse = [[j1, j2, ''.join(a[i1:i2])] for tag, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
        revisions[path] = {'before': expected, 'after': identity(after), 'reverse': reverse,
                           'before_commit': BASE}
        facts.append(extract(native, path, after, ()))
    facts.append(extract(native, ADDED, read_current(ADDED), ()))
    return revisions, {'schema_version': 1, 'before_commit': BASE,
        'reference': {'commit': REFERENCE_COMMIT, 'path': REFERENCE_PATH, **pin},
        'capture': 'tools/capture_release_workflow_inputs.py; frozen independent native extractor',
        'script_facts': facts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    revisions, manifest = capture(lambda commit, path: subprocess.check_output(
        ['git', 'show', commit+':'+path], cwd=ROOT), lambda path: (ROOT/path).read_bytes())
    for name, value in (('release_workflow_revision.json', revisions),
                        ('release_workflow_script_facts/manifest.json', manifest)):
        target = args.output/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print('Captured two reversible release sources and three independent current facts')


if __name__ == '__main__':
    main()
