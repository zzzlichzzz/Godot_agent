"""Capture the missing-helper guard composed with the frozen background updater."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

from tools.capture_native_semantics import REFERENCE_COMMIT, REFERENCE_PATH, extract, load_reference


ROOT = Path(__file__).resolve().parents[1]
BASE = '2de765dff5495707be00c2494b3037ee40af57a9'
CHANGE = 'cfa8cc1dde25dd0a70dc456562c4870c15604fce'
PATH = 'editor/native/agent_updater.gd'
BEFORE = [8080, '7df2d2a6007e338396417259e4d3caec138a44683443edd152091cde498c365c']
DEVELOPMENT = [8398, 'bdafcc7d619800e466133d973c55f4a4fd428547488fe23465c65f105a403a98']
AFTER = [8326, '7c29649f3b369f0b6722ce3c9b4b1c0b33d73e1fafaf5697dbfd6f3840e8a585']


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def capture(read_git, read_current):
    before, development = read_git(BASE, PATH), read_git(CHANGE, PATH)
    if identity(before) != BEFORE or identity(development) != DEVELOPMENT:
        raise ValueError('Updater source differs from reviewed Git pins')
    start = development.index(b'\t\tvar source := _addon.path_join("python/dist/" + filename)\n')
    end = development.index(b'\t\t_job = ', start)
    guard = development[start:end]
    if before.count(b'\tif fresh:\n') != 1:
        raise ValueError('Background updater guard insertion is ambiguous')
    after = before.replace(b'\tif fresh:\n', b'\tif fresh:\n' + guard, 1)
    if identity(after) != AFTER or read_current(PATH) != after:
        raise ValueError('Current updater differs from the reviewed guard-only composition')
    a, b = before.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True)
    reverse = [[j1, j2, ''.join(a[i1:i2])] for tag, i1, i2, j1, j2 in
        difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
    revision = {PATH: dict(before=BEFORE, after=AFTER, reverse=reverse,
                          before_commit=BASE, change_commit=CHANGE)}
    scene = json.loads((ROOT/'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes())
    pin = scene['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_git(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    manifest = dict(schema_version=1, before_commit=BASE, change_commit=CHANGE,
        reference=dict(commit=REFERENCE_COMMIT, path=REFERENCE_PATH, **pin),
        capture='tools/capture_missing_updater_inputs.py; frozen independent native extractor',
        script_facts=[extract(native, PATH, after, ())])
    return revision, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    output = parser.parse_args().output
    revision, manifest = capture(lambda commit, path: subprocess.check_output(
        ['git', 'show', commit+':'+path], cwd=ROOT), lambda path: (ROOT/path).read_bytes())
    for name, value in (('missing_updater_revision.json', revision),
                        ('missing_updater_script_facts/manifest.json', manifest)):
        target = output/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print('Captured the guard-only updater composition and independent current facts')


if __name__ == '__main__':
    main()
