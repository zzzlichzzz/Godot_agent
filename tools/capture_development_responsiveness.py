"""Capture the development-only entry-point delta around the responsiveness fix."""
import argparse
import difflib
import json
from pathlib import Path
import subprocess

from tools.capture_native_semantics import extract, load_reference, REFERENCE_COMMIT, REFERENCE_PATH
from tools.capture_responsiveness_inputs import CORPUS, identity, pinned_sources


ROOT = Path(__file__).resolve().parents[1]
RELEASE_BASE = '831e6a5eb995d2a396d15eee32b9aabf77fe843e'
DEVELOPMENT_BASE = 'a85622f641b0f4467fbb7a4aff096afca7cbae08'
ENTRY = 'editor/native/agent_entry.gd'
DEVELOPMENT_FILES = {
    ENTRY: [26062, '5618495aa8afb82270d0c110fbf73f781830f5d8b216bba52b8c0c2f426f0ca8'],
    'editor/native/agent_server.gd': [14232, 'f78aadaea6e793cef195a1e43cb13d310ff6c35977bbb553f8401bd1d6dc1e06'],
}
DEVELOPMENT_FACTS = {
    'editor/core/modeling_scene_io.gd': [7258, 'f90104d081a18f66fbe40ecc4eaff71c2467f6e77d56bc17aa480f5e524780de'],
    'editor/native/modeling/actions.gd': [4003, '3bcd830eb6d85210b820a37ecf80ea9ac28845d7149dd1c7c29d8af1604e65ea'],
    'editor/native/modeling/client.gd': [2480, '909beb81bf9ace107b75e65a7d4552e708ff4d1701a402bc4b244769d221109b'],
    'editor/native/modeling/gizmo.gd': [2452, 'ba28910c56354de87c878fad7eece23b8d3ce13944149e037d54231cd9277f16'],
    'editor/native/modeling/inspector.gd': [5514, '796d50a0fb8dbde0ac5a1c5c709a5f1886bf0127eb5af64bf710f109789f7cfa'],
    'editor/native/modeling/publication.gd': [11088, 'daa98aa10650924382ac7f584ecd5bdf28545aefaf074dc6a194a0f15c549f14'],
    'editor/native/modeling/viewport.gd': [7578, '7119c6066d1b51a0643f4393aba979d8ab1c30929ce4c017dd356e2185d7b0e8'],
    'editor/native/modeling/workspace.gd': [15502, 'e3da2753ad086bf741f9db4ec34f25f8e0c9d82770bffb1a6656a4199aefc9e6'],
}
REVISION_PATH = CORPUS / 'responsiveness_revision.json'
MODEL_REVISION_PATH = CORPUS / 'development_modeling_revision.json'
MANIFEST_PATH = CORPUS / 'responsiveness_script_facts/manifest.json'


def _transition(before, after):
    a = before.decode('utf-8').splitlines(True)
    b = after.decode('utf-8').splitlines(True)
    reverse = [[j1, j2, ''.join(a[i1:i2])] for tag, i1, i2, j1, j2 in
        difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
    return {'before': identity(before), 'after': identity(after), 'reverse': reverse}


def capture(read_git, read_current):
    pins = pinned_sources()
    modeling = {}
    for path, expected_development in DEVELOPMENT_FILES.items():
        release = read_git(RELEASE_BASE, path)
        development = read_git(DEVELOPMENT_BASE, path)
        current = read_current(path)
        if identity(release) != pins[path]:
            raise ValueError('Release preimage differs from preserved source pins: ' + path)
        if identity(development) != expected_development:
            raise ValueError('Development source differs from its reviewed pin: ' + path)
        modeling[path] = _transition(release, development)
        if path == ENTRY:
            entry_current = current
            entry_development = development

    revisions = json.loads(REVISION_PATH.read_bytes())
    prior = revisions[ENTRY]
    if prior['before'] != identity(entry_development):
        raise ValueError('Responsiveness input does not match the development preimage')
    revisions[ENTRY] = _transition(entry_development, entry_current)

    pin = json.loads((CORPUS/'scene_deps/manifest.json').read_bytes())['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_git(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    facts = json.loads(MANIFEST_PATH.read_bytes())
    old_facts = {fact['path']: fact for fact in facts['script_facts']}
    old = old_facts[ENTRY]
    entry_fact = extract(native, ENTRY, entry_current, old['connected'])
    server_old = next(fact for fact in json.loads((CORPUS/'t1_script_facts/manifest.json').read_bytes())['script_facts']
        if fact['path'] == 'editor/native/agent_server.gd')
    server_current = read_current('editor/native/agent_server.gd')
    current_facts = {ENTRY: entry_fact,
        server_old['path']: extract(native, server_old['path'], server_current, server_old['connected'])}
    for path, expected in DEVELOPMENT_FACTS.items():
        development = read_git(DEVELOPMENT_BASE, path)
        current = read_current(path)
        if identity(development) != expected or current != development:
            raise ValueError('Development-only script differs from its frozen capture: ' + path)
        current_facts[path] = extract(native, path, current, ())
    order = list(old_facts)
    for path in current_facts:
        if path not in order:
            order.append(path)
    facts['script_facts'] = [current_facts[path] if path in current_facts else old_facts[path]
        for path in order]
    return revisions, modeling, facts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    output = parser.parse_args().output
    revisions, modeling, facts = capture(lambda commit, path: subprocess.check_output(
        ['git', 'show', commit+':'+path], cwd=ROOT), lambda path: (ROOT/path).read_bytes())
    output.mkdir(parents=True, exist_ok=True)
    for relative, data in (
        ('responsiveness_revision.json', revisions),
        ('development_modeling_revision.json', modeling),
        ('responsiveness_script_facts/manifest.json', facts),
    ):
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((json.dumps(data, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print('Captured development-only source deltas and independent current facts')


if __name__ == '__main__':
    main()
