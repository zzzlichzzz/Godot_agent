"""Capture reviewed UI source deltas and independent facts, never replace old pins."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

from tools.capture_native_semantics import extract, load_reference, REFERENCE_COMMIT, REFERENCE_PATH


ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / 'fixtures/corpus/scene_model'
BEFORE = '831e6a5eb995d2a396d15eee32b9aabf77fe843e'
PATHS = tuple('editor/native/' + name + '.gd' for name in (
    'agent_entry', 'agent_panel', 'agent_panel_part1', 'agent_panel_part3', 'agent_updater'))
ADDED = 'editor/native/agent_update_launch.gd'


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def pinned_sources():
    pins = {}
    for name in ('scene_deps', 't1_script_facts', 'd122_script_facts',
                 'd134_script_facts', 'maintenance_script_facts'):
        for fact in json.loads((CORPUS/name/'manifest.json').read_bytes())['script_facts']:
            pins[fact['path']] = [fact['bytes'], fact['sha256']]
    for name in ('d128', 'd129', 'd131', 'd132', 'd133', 'd134', 'post_d134_maintenance',
                 'secondary_surfaces', 'input_hint', 'permanent_live_input', 'api_cache_wire', 'loading_notice'):
        for path, spec in json.loads((CORPUS/(name+'_revision.json')).read_bytes()).items():
            pins[path] = spec['after']
    semantics = json.loads((CORPUS/'native_semantic_revision.json').read_bytes())['files']
    for path, spec in semantics.items():
        pins[path] = [spec['after']['bytes'], spec['after']['sha256']]
    return pins


def capture(read_git, read_current):
    pin = json.loads((CORPUS/'scene_deps/manifest.json').read_bytes())['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_git(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    pins, revisions, facts = pinned_sources(), {}, []
    for path in PATHS:
        before, after = read_git(BEFORE, path), read_current(path)
        if identity(before) != pins[path]:
            raise ValueError('Preimage differs from preserved source pin: ' + path)
        old = extract(native, path, before, ())
        fact = extract(native, path, after, old['connected'])
        a, b = before.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True)
        reverse = [[j1, j2, ''.join(a[i1:i2])] for tag, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
        revisions[path] = {'before': pins[path], 'after': identity(after), 'reverse': reverse,
                           'before_commit': BEFORE}
        facts.append(fact)
    facts.append(extract(native, ADDED, read_current(ADDED), ()))
    manifest = {'schema_version': 1, 'before_commit': BEFORE,
        'reference': {'commit': REFERENCE_COMMIT, 'path': REFERENCE_PATH, **pin},
        'capture': 'tools/capture_responsiveness_inputs.py; independently pinned native extractor',
        'script_facts': facts}
    return revisions, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    revisions, manifest = capture(lambda commit, path: subprocess.check_output(
        ['git', 'show', commit+':'+path], cwd=ROOT), lambda path: (ROOT/path).read_bytes())
    args.output.mkdir(parents=True, exist_ok=True)
    for name, data in (('responsiveness_revision.json', revisions),
                       ('responsiveness_script_facts/manifest.json', manifest)):
        target = args.output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((json.dumps(data, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print('Captured five reversible source transitions and six independent current facts')


if __name__ == '__main__':
    main()
