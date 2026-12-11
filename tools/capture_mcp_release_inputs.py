"""Capture the approved MCP delta and independent facts without rebinding old pins."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

from tools.capture_native_semantics import REFERENCE_COMMIT, REFERENCE_PATH, extract, load_reference


ROOT = Path(__file__).resolve().parents[1]
BASE = '55523866711fffe2280c139554e46fe717792108'
PINS = {
    'python/runtime/bootstrap.py': [11716, 'f1a4799c0c0af3765ad10e7cfbd01a65b4e0252dd975cb4fc566b7fa2eeeb4c6'],
    'python/substrate/editing/scene_actions.py': [17246, '0aaef0aa4efc30e4ce5bcef2b7ddae6a6033df45700f53bda3d2d109aaabbc96'],
    'editor/native/agent_entry.gd': [25084, 'c138040e30e81329d1b47baa6f16dfdb055c6f93492fcad7c006f065a739bca1'],
    'editor/core/scene_property_adapter.gd': [3803, 'bc05fbb8854708645b764b1623c7828836e71e5004c8d42dab0c6aaa3c6407c5'],
}
ADDED = 'editor/native/agent_mcp_context.gd'


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def capture(read_git, read_current):
    manifest = json.loads((ROOT / 'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes())
    pin = manifest['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_git(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    revisions, facts = {}, []
    for path, expected in PINS.items():
        before, after = read_git(BASE, path), read_current(path)
        if identity(before) != expected:
            raise ValueError('MCP baseline differs from the preserved pin: ' + path)
        old, new = before.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True)
        reverse = [[j1, j2, ''.join(old[i1:i2])] for tag, i1, i2, j1, j2 in
                   difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if tag != 'equal']
        revisions[path] = dict(before=expected, after=identity(after), reverse=reverse, before_commit=BASE)
        if path.endswith('.gd'):
            facts.append(extract(native, path, after, ()))
    facts.append(extract(native, ADDED, read_current(ADDED), ()))
    return revisions, dict(schema_version=1, before_commit=BASE,
                          reference=dict(commit=REFERENCE_COMMIT, path=REFERENCE_PATH, **pin),
                          capture='tools/capture_mcp_release_inputs.py; frozen independent native extractor',
                          script_facts=facts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    revisions, manifest = capture(lambda commit, path: subprocess.check_output(
        ['git', 'show', commit + ':' + path], cwd=ROOT), lambda path: (ROOT / path).read_bytes())
    for name, document in (('runtime/mcp_release_revision.json', revisions),
                           ('scene_model/mcp_release_script_facts/manifest.json', manifest)):
        target = args.output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write((json.dumps(document, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print('Captured four exact MCP source transitions and three independent native facts')


if __name__ == '__main__':
    main()
