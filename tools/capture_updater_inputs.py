"""Capture the exact updater overlay without replacing historical source facts."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

from tools.capture_native_semantics import REFERENCE_COMMIT, REFERENCE_PATH, extract, load_reference


ROOT = Path(__file__).resolve().parents[1]
BASE = '37cd694b4e47bc2cdd2399752998f0a4cd62142a'
BASE_PINS = {
    'editor/native/agent_locale.gd': [95252, 'fda7bfeac4627345f721f4e36cc82403842e7c90d940983791a78d1f9794c361'],
    'editor/native/agent_panel_part4.gd': [58242, 'f47ac61a72e08fedf67a3a666c174b7f8b75b74a2195613f5bf4c3ede522657d'],
    'editor/native/agent_updater.gd': [8080, '7df2d2a6007e338396417259e4d3caec138a44683443edd152091cde498c365c'],
    'editor/native/agent_update_launch.gd': [2682, 'eb8244576d45d75a2f02a4762b1f6f937ab6b631279f4a6491484723b6280161'],
}


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def capture(read_git, read_current):
    scene = json.loads((ROOT/'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes())
    pin = scene['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_git(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    revisions, facts = {}, []
    for path, expected in BASE_PINS.items():
        before, after = read_git(BASE, path), read_current(path)
        if identity(before) != expected:
            raise ValueError('Updater baseline differs from frozen pin: '+path)
        old = extract(native, path, before, ())
        a, b = before.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True)
        reverse = [[j1, j2, ''.join(a[i1:i2])] for tag, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
        revisions[path] = {'before': expected, 'after': identity(after), 'reverse': reverse,
                           'before_commit': BASE}
        facts.append(extract(native, path, after, old['connected']))
    return revisions, {'schema_version': 1, 'before_commit': BASE,
        'reference': {'commit': REFERENCE_COMMIT, 'path': REFERENCE_PATH, **pin},
        'capture': 'tools/capture_updater_inputs.py; frozen independent native extractor',
        'script_facts': facts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    revisions, manifest = capture(lambda commit, path: subprocess.check_output(
        ['git', 'show', commit+':'+path], cwd=ROOT), lambda path: (ROOT/path).read_bytes())
    for name, value in (('updater_revision.json', revisions),
                        ('updater_script_facts/manifest.json', manifest)):
        target = args.output/name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print('Captured four reversible updater sources and four independent current facts')


if __name__ == '__main__':
    main()
