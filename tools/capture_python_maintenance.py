"""Capture reviewed Python source transitions from immutable Git blobs.

Existing pins and observations are read-only. This tool records byte provenance,
not behavior expectations; ordinary tests never execute historical source code.
"""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
BASE_COMMIT = '42edc0700d74d2ffec4eae05396bd6e38abe5266'
BOOTSTRAP_COMMIT = '7ae19b168d6aadada1c937aa9cfb90b977ecface'
AFTER_COMMIT = '0ba5a49e5f408dc078d2a0dcd9a8948ad9ebbc32'
RECEIPT_COMMIT = '149535cc6cf73d9b5be3d5e36a45a262c61a4f92'
CHAT_STORE = 'python/substrate/llm/api/chat_store.py'
CONTEXT_AFTER_COMMIT = '6309108d5739889284aa841031e232ca62355469'
CONTEXT_PATHS = (
    'python/substrate/context/librarian.py',
    'python/substrate/context/ml_project_index.py',
)
CONTEXT_PINS = {
    'python/substrate/context/librarian.py': [
        97676, '340b5dd2be96ebc4fd2e920889b275f66d9f70e4e1284bc11676db6a96551ad9'],
    'python/substrate/context/ml_project_index.py': [
        65753, '2f7694a91a48e294d40b70ada35feec355c16c7f2889d492900a5ff3839a18cb'],
}
PARSERS = ('ai_parser', 'qwen_parser', 'kimi_parser', 'deepseek_parser')
REFACTORS = ('symbol_refactor_part1', 'symbol_refactor_part3')


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def pinned_preimages():
    corpus = ROOT / 'fixtures/corpus'
    browser = json.loads((corpus / 'browser/runtime/manifest.json').read_bytes())
    pins = {f'python/substrate/llm/parsers/{name}.py':
        [browser['native_pins'][name][key] for key in ('bytes', 'sha256')]
        for name in PARSERS}
    a3 = json.loads((corpus / 'assistant/judge/reference/A3/manifest.json').read_bytes())
    for name in REFACTORS:
        pins[f'python/substrate/code_intel/{name}.py'] = [
            a3['sources'][name][key] for key in ('bytes', 'sha256')]
    api = json.loads((corpus / 'llm/api/manifest.json').read_bytes())
    for name in ('server/md_to_bbcode.py', 'server/chat_store.py'):
        record = api['sources'][name]
        pins[record['destination']] = [record['pin'][key] for key in ('bytes', 'sha256')]
    d130 = json.loads((corpus / 'runtime/d130_revision.json').read_bytes())
    pins['python/runtime/bootstrap.py'] = d130['python/runtime/bootstrap.py']['after']
    pins.update(CONTEXT_PINS)
    return pins


def capture(read_source):
    result = {}
    for path, pin in pinned_preimages().items():
        commit = BOOTSTRAP_COMMIT if path == 'python/runtime/bootstrap.py' else BASE_COMMIT
        before = read_source(commit, path)
        if identity(before) != pin:
            raise ValueError('Historical preimage differs from existing pin: ' + path)
        after_commit = RECEIPT_COMMIT if path == CHAT_STORE else AFTER_COMMIT
        if path in CONTEXT_PATHS:
            after_commit = CONTEXT_AFTER_COMMIT
        after = read_source(after_commit, path)
        old_lines = before.decode('utf-8').splitlines(True)
        new_lines = after.decode('utf-8').splitlines(True)
        reverse = [[c, d, ''.join(old_lines[a:b])] for tag, a, b, c, d in
            difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_opcodes()
            if tag != 'equal']
        result[path] = {'before': pin, 'after': identity(after), 'reverse': reverse,
            'source': {'before_commit': commit, 'after_commit': after_commit,
                'derivation': 'exact Git blobs; original acceptance pins unchanged'}}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    def read_source(commit, path):
        return subprocess.check_output(['git', 'show', commit + ':' + path], cwd=ROOT)
    result = capture(read_source)
    args.output.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Captured {len(result)} historical Python source transitions: {args.output}')


if __name__ == '__main__':
    main()
