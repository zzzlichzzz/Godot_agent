"""Capture the reviewed continuation UI delta without replacing older facts."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

from tools.capture_native_semantics import REFERENCE_COMMIT, REFERENCE_PATH, extract, load_reference


ROOT = Path(__file__).resolve().parents[1]
BASE = '1191f893685708db0c8d7ec7f9deab0b3403f2bd'
CHANGE = '5c579d23620b2cae3f4316a6de861e18061c4b19'
PATH = 'editor/native/agent_panel_part2.gd'
BEFORE = [67007, 'c2c5df4066b188f6f4cecbae5678fff688d7b16f4aa5eeb6673abdf71b9bd587']
AFTER = [68772, '8be04b901bdd3a0f221d6907392af284e5296743758ce45a4e238feee9c0d535']


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def capture(read_git, read_current):
    before, after = read_git(BASE, PATH), read_git(CHANGE, PATH)
    if identity(before) != BEFORE or identity(after) != AFTER:
        raise ValueError('Continuation source differs from reviewed Git pins')
    if read_current(PATH) != after:
        raise ValueError('Current continuation UI differs from the reviewed release change')
    a, b = before.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True)
    reverse = [[j1, j2, ''.join(a[i1:i2])] for tag, i1, i2, j1, j2 in
        difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
    revision = {PATH: dict(before=BEFORE, after=AFTER, reverse=reverse,
                          before_commit=BASE, after_commit=CHANGE)}
    scene = json.loads((ROOT/'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes())
    pin = scene['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_git(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    manifest = dict(schema_version=1, before_commit=BASE, after_commit=CHANGE,
        reference=dict(commit=REFERENCE_COMMIT, path=REFERENCE_PATH, **pin),
        capture='tools/capture_task_continuation_inputs.py; frozen independent native extractor',
        script_facts=[extract(native, PATH, after, ())])
    return revision, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    output = parser.parse_args().output
    revision, manifest = capture(lambda commit, path: subprocess.check_output(
        ['git', 'show', commit+':'+path], cwd=ROOT), lambda path: (ROOT/path).read_bytes())
    for name, value in (('task_continuation_revision.json', revision),
                        ('task_continuation_script_facts/manifest.json', manifest)):
        target = output/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print('Captured the reversible continuation UI and independent current facts')


if __name__ == '__main__':
    main()
