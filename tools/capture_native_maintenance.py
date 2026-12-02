"""Capture the missing historical source interval, never the working tree.

This is fixture provenance, not a new extraction oracle. Existing hashes and
business expectations are read-only. Run with --output to reproduce the added
revision JSON; normal tests use that JSON without Git or this capture tool.
"""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT/'fixtures/corpus/scene_model'
BEFORE_COMMIT = 'f5c3b4f6d2c7dc3bd1db01ad8ff036ccabce6894'
AFTER_COMMIT = '7162c57aef6267134c88434824e43bce915ac120'
PATHS = (
    'editor/bridge/verbs/scene/scene_executor.gd', 'editor/core/lifecycle.gd',
    'editor/core/structural_overlay.gd', 'editor/harness/bridge_probe.gd',
    *(f'editor/native/{name}.gd' for name in (
        'agent_locale', 'agent_panel', 'agent_panel_part1', 'agent_panel_part2',
        'agent_panel_part3', 'agent_panel_part4', 'agent_read_consent',
        'agent_server', 'agent_server_link', 'agent_start_screen', 'agent_updater')),
)


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def remove_interval(text, start, stop):
    if text.count(start) != 1:
        raise ValueError('Historical source interval is ambiguous')
    left = text.index(start)
    right = text.index(stop, left + len(start))
    return text[:left] + text[right:]


def before_rename_report(path, raw):
    """Recover the D133 intermediate preceding later edits in the same commit."""
    text = raw.decode('utf-8')
    if path.endswith('/agent_locale.gd'):
        lines = text.splitlines(True)
        removed = [line for line in lines if '"rename_report_missing":' in line]
        if len(removed) != 2:
            raise ValueError('Historical locale additions are ambiguous')
        text = ''.join(line for line in lines if line not in removed)
    elif path.endswith('/agent_panel_part2.gd'):
        text = remove_interval(text, 'static func _request_rename_report(',
            'static func _on_request_completed(')
        old = '["chat", "read_decision", "rename_report"]'
        if text.count(old) != 1:
            raise ValueError('Historical request kinds are ambiguous')
        text = text.replace(old, '["chat", "read_decision"]', 1)
        text = remove_interval(text, '\tif kind == "rename_report":\n',
            '\n\tif response_code == 200')
        old = ('\t\tif kind == "confirm" and json.get("rename_report_request") is Dictionary:\n'
            '\t\t\t_request_rename_report(panel, json.rename_report_request)\n')
        if text.count(old) != 1:
            raise ValueError('Historical rename-report call is ambiguous')
        text = text.replace(old, '', 1)
    return text.encode('utf-8')


def pinned_preimages():
    pins = {}
    for name in ('scene_deps', 't1_script_facts', 'd122_script_facts', 'd134_script_facts'):
        for fact in json.loads((CORPUS/name/'manifest.json').read_bytes())['script_facts']:
            pins[fact['path']] = [fact['bytes'], fact['sha256']]
    # The latest already-captured revision for each affected source is the
    # bridge preimage. Do not derive these expectations from the chosen Git blob.
    for name in ('d128', 'd129', 'd131', 'd132', 'd133', 'd134'):
        for path, spec in json.loads((CORPUS/f'{name}_revision.json').read_bytes()).items():
            pins[path] = spec['after']
    pins['editor/native/agent_panel_part4.gd'] = [57133,
        'cc7fd21b1678922899e0289375e0880f361c9de917bfe21165dd4470c3606cdf']
    pins['editor/native/agent_start_screen.gd'] = [203818,
        'e0a170679c0c5c4ba8ab165205f06079ef44332a9a7bb18b36df6b2c5caaae38']
    return pins


def capture(read_source):
    pins = pinned_preimages()
    result = {}
    for path in PATHS:
        before = before_rename_report(path, read_source(BEFORE_COMMIT, path))
        if identity(before) != pins[path]:
            raise ValueError('Historical preimage differs from existing pin: ' + path)
        after = read_source(AFTER_COMMIT, path)
        old_lines = before.decode('utf-8').splitlines(True)
        new_lines = after.decode('utf-8').splitlines(True)
        reverse = [[c, d, ''.join(old_lines[a:b])] for tag, a, b, c, d in
            difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_opcodes()
            if tag != 'equal']
        result[path] = {'before': pins[path], 'after': identity(after), 'reverse': reverse,
            'source': {'before_commit': BEFORE_COMMIT, 'after_commit': AFTER_COMMIT,
                'derivation': 'before_rename_report' if path.endswith(
                    ('/agent_locale.gd', '/agent_panel_part2.gd')) else 'exact Git blob'}}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    def read_source(commit, path):
        return subprocess.check_output(['git', 'show', commit + ':' + path], cwd=ROOT)
    result = capture(read_source)
    args.output.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Captured {len(result)} historical source transitions: {args.output}')


if __name__ == '__main__':
    main()
