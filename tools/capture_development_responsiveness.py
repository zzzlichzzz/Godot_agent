"""Capture the development-only entry-point delta around the responsiveness fix."""
import argparse
import difflib
import json
from pathlib import Path
import subprocess

from tools.capture_native_semantics import extract, load_reference, REFERENCE_COMMIT, REFERENCE_PATH
from tools.capture_responsiveness_inputs import CORPUS, identity, pinned_sources
from tests.py.panel_tf.source_inputs import before_integration_0104, before_server_launch


ROOT = Path(__file__).resolve().parents[1]
RELEASE_BASE = '831e6a5eb995d2a396d15eee32b9aabf77fe843e'
DEVELOPMENT_BASE = '75066f8517ebab2c1a917b0b9e756889dd16c850'
RESPONSIVENESS_COMMIT = '6c2ad1dfc7fb3a21e0e0fdfcfaba2ccaf5ba7e37'
ENTRY = 'editor/native/agent_entry.gd'
DEVELOPMENT_FILES = {
    ENTRY: [26431, '24455f8b9c805459687decf263c8f815cf7ea80963f3c2a076ac622382a8c967'],
    'editor/native/agent_server.gd': [14232, 'f78aadaea6e793cef195a1e43cb13d310ff6c35977bbb553f8401bd1d6dc1e06'],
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
        if identity(release) != pins[path]:
            raise ValueError('Release preimage differs from preserved source pins: ' + path)
        if identity(development) != expected_development:
            raise ValueError('Development source differs from its reviewed pin: ' + path)
        modeling[path] = _transition(release, development)

    # Read the original release captures from immutable Git, never our output.
    relative = lambda path: path.relative_to(ROOT).as_posix()
    revisions = json.loads(read_git(RESPONSIVENESS_COMMIT, relative(REVISION_PATH)))
    facts = json.loads(read_git(RESPONSIVENESS_COMMIT, relative(MANIFEST_PATH)))
    entry_development = read_git(DEVELOPMENT_BASE, ENTRY)
    try:
        entry_current = before_integration_0104(ENTRY, read_current(ENTRY))
    except ValueError as exc:
        raise ValueError('Entry differs outside the reviewed integration edit') from exc
    old = b'send_btn.size_flags_vertical = Control.SIZE_SHRINK_END'
    new = b'send_btn.size_flags_vertical = Control.SIZE_FILL'
    if entry_development.count(old) != 1 or entry_current != entry_development.replace(old, new, 1):
        raise ValueError('Entry differs outside the reviewed responsiveness edit')
    revisions[ENTRY] = _transition(entry_development, entry_current)
    revisions[ENTRY]['before_commit'] = DEVELOPMENT_BASE

    pin = json.loads((CORPUS/'scene_deps/manifest.json').read_bytes())['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_git(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    old_facts = {fact['path']: fact for fact in facts['script_facts']}
    for path, fact in old_facts.items():
        if path != ENTRY and identity(before_server_launch(path, read_current(path))) != [fact['bytes'], fact['sha256']]:
            raise ValueError('Release responsiveness source drifted: ' + path)
    entry_fact = extract(native, ENTRY, entry_current, old_facts[ENTRY]['connected'])
    server_old = next(fact for fact in json.loads((CORPUS/'t1_script_facts/manifest.json').read_bytes())['script_facts']
        if fact['path'] == 'editor/native/agent_server.gd')
    server_current = read_current('editor/native/agent_server.gd')
    if server_current != read_git(DEVELOPMENT_BASE, server_old['path']):
        raise ValueError('Development server source drifted')
    current_facts = {ENTRY: entry_fact,
        server_old['path']: extract(native, server_old['path'], server_current, server_old['connected'])}
    captured = set(old_facts)
    for name in ('scene_deps', 't1_script_facts', 'd122_script_facts',
                 'd134_script_facts', 'maintenance_script_facts', 'server_launch_script_facts',
                 'release_workflow_script_facts'):
        captured.update(fact['path'] for fact in json.loads(
            (CORPUS/name/'manifest.json').read_bytes())['script_facts'])
    required = {path.relative_to(ROOT).as_posix() for path in (ROOT/'editor').rglob('*.gd')}
    for path in sorted(required - captured - set(current_facts)):
        current = read_current(path)
        if current != read_git(DEVELOPMENT_BASE, path):
            raise ValueError('Development-only script differs from its frozen capture: ' + path)
        current_facts[path] = extract(native, path, current, ())
    order = list(old_facts)
    for path in current_facts:
        if path not in order:
            order.append(path)
    facts['script_facts'] = [current_facts[path] if path in current_facts else old_facts[path]
        for path in order]
    facts['development_commit'] = DEVELOPMENT_BASE
    facts['capture'] = 'tools/capture_development_responsiveness.py; frozen independent native extractor'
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
