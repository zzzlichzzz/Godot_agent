"""Prove intentional native script changes without replacing historical goldens."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
from types import ModuleType


ROOT = Path(__file__).resolve().parents[1]
REFERENCE_COMMIT = 'ba0535d4dec43c32750e601a6ca86e377abc6af3'
REFERENCE_PATH = 'godot_agent/python/godot_tools/scene_deps.py'
BEFORE_COMMIT = '42edc0700d74d2ffec4eae05396bd6e38abe5266'
AFTER_COMMIT = '2ee84971abd69daa0e77d78d875a3d58c4067af0'
PATHS = tuple('editor/native/' + name + '.gd' for name in (
    'agent_panel', 'agent_panel_part1', 'agent_start_screen', 'agent_updater'))


def identity(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def load_reference(raw, pin):
    if identity(raw) != pin:
        raise ValueError('Independent native extractor differs from frozen pin')
    module = ModuleType('frozen_native_scene_deps')
    exec(compile(raw, REFERENCE_PATH, 'exec'), module.__dict__)
    return module


def original_facts():
    manifest = ROOT/'fixtures/corpus/scene_model/t1_script_facts/manifest.json'
    return {fact['path']: fact for fact in json.loads(manifest.read_bytes())['script_facts']
        if fact['path'] in PATHS}


def extract(native, path, raw, methods):
    text = raw.decode('utf-8', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
    handlers = native.extract_handlers(text)
    return {'path': path, **identity(raw), 'LF': raw.count(b'\n'),
        'CRLF': raw.count(b'\r\n'), 'handlers': handlers,
        'custom_signals': sorted(native._collect_custom_signals({path: text})),
        'connected': {method: native._method_connected_in_code(method, {path: text})
            for method in dict.fromkeys((*methods, *handlers))}}


def capture(read_source):
    manifest = ROOT/'fixtures/corpus/scene_model/scene_deps/manifest.json'
    pin = json.loads(manifest.read_bytes())['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_source(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    originals, files = original_facts(), {}
    for path in PATHS:
        before = read_source(BEFORE_COMMIT, path)
        old = originals[path]
        if identity(before) != {key: old[key] for key in ('bytes', 'sha256')}:
            raise ValueError('Historical source differs from original pin: ' + path)
        if extract(native, path, before, old['connected']) != old:
            raise ValueError('Independent reference differs from original golden: ' + path)
        after = read_source(AFTER_COMMIT, path)
        a, b = before.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True)
        reverse = [[j1, j2, ''.join(a[i1:i2])] for tag, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
        files[path] = {'before': old, 'after': extract(native, path, after, old['connected']),
            'reverse': reverse}
    return {'schema_version': 1, 'before_commit': BEFORE_COMMIT, 'after_commit': AFTER_COMMIT,
        'reference': {'commit': REFERENCE_COMMIT, 'path': REFERENCE_PATH, **pin},
        'capture': 'tools/capture_native_semantics.py; frozen independent functions on both versions',
        'files': files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    def read_source(commit, path):
        return subprocess.check_output(['git', 'show', commit + ':' + path], cwd=ROOT)
    result = capture(read_source)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f"Captured {len(result['files'])} reversible semantic transitions: {args.output}")


if __name__ == '__main__':
    main()
