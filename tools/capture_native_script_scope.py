"""Extend source coverage using the frozen native extractor, not its replacement.

Both the independent reference and the five additional inputs come from fixed
historical Git commits. Ordinary tests consume the captured JSON without Git.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from types import ModuleType


ROOT = Path(__file__).resolve().parents[1]
REFERENCE_COMMIT = 'ba0535d4dec43c32750e601a6ca86e377abc6af3'
REFERENCE_PATH = 'godot_agent/python/godot_tools/scene_deps.py'
SOURCE_COMMIT = '8a57a23f4c562e47750797d4b7c8977e30b15fee'
PATHS = tuple('editor/native/' + name + '.gd' for name in (
    'agent_browser_setup', 'agent_navigation_link', 'agent_release_notes',
    'agent_update_offer', 'linux_setup_process'))


def identity(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def load_reference(raw, pin):
    if identity(raw) != pin:
        raise ValueError('Independent native extractor differs from frozen pin')
    module = ModuleType('frozen_native_scene_deps')
    exec(compile(raw, REFERENCE_PATH, 'exec'), module.__dict__)
    return module


def capture(read_source):
    frozen = json.loads((ROOT / 'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes())
    pin = frozen['reference']['files']['godot_tools/scene_deps.py']
    native = load_reference(read_source(REFERENCE_COMMIT, REFERENCE_PATH), pin)
    facts = []
    for path in PATHS:
        raw = read_source(SOURCE_COMMIT, path)
        text = raw.decode('utf-8', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
        handlers = native.extract_handlers(text)
        methods = dict.fromkeys(('_on_button_pressed', '_on_my_event', *handlers))
        facts.append({'path': path, **identity(raw), 'LF': raw.count(b'\n'),
            'CRLF': raw.count(b'\r\n'), 'handlers': handlers,
            'custom_signals': sorted(native._collect_custom_signals({path: text})),
            'connected': {method: native._method_connected_in_code(method, {path: text})
                for method in methods}})
    return {'schema_version': 1, 'source_commit': SOURCE_COMMIT,
        'reference': {'commit': REFERENCE_COMMIT, 'path': REFERENCE_PATH, **pin},
        'capture': 'tools/capture_native_script_scope.py; actual pinned native functions; no replacement imports',
        'script_facts': facts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    def read_source(commit, path):
        return subprocess.check_output(['git', 'show', commit + ':' + path], cwd=ROOT)
    result = capture(read_source)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f"Captured {len(result['script_facts'])} additional native script facts: {args.output}")


if __name__ == '__main__':
    main()
