"""Bridge the committed reference-body fix to the unchanged native parser pin."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

if __package__:
    from .native_stage_revision import before_stages
else:
    from native_stage_revision import before_stages


ROOT = Path(__file__).resolve().parents[1]
BASE = '1191f893685708db0c8d7ec7f9deab0b3403f2bd'
PATH = 'python/substrate/llm/parsers/parser_base.py'
BEFORE = [198211, '7b2ce9f14695416e12da1fe0590858b0e9ae9f96a8301eb5661b19f7364dd4f2']
AFTER = [197962, 'fe2817db940aaf8e7e5515862edc9bac690fcb99bb46753dccd316b9cbd8d3d4']


def identity(raw):
    return [len(raw), hashlib.sha256(raw).hexdigest()]


def capture(read_git, read_current):
    pin = json.loads((ROOT/'fixtures/corpus/browser/runtime/manifest.json').read_bytes())['native_pins']['parser_base']
    before, after = read_git(BASE, PATH), before_stages(PATH, read_current(PATH))
    if identity(before) != BEFORE or BEFORE != [pin['bytes'], pin['sha256']]:
        raise ValueError('Attached-reference baseline differs from frozen native pin')
    if identity(after) != AFTER:
        raise ValueError('Unreviewed attached-reference endpoint')
    a, b = before.decode('utf-8').splitlines(True), after.decode('utf-8').splitlines(True)
    reverse = [[j1, j2, ''.join(a[i1:i2])] for tag, i1, i2, j1, j2 in
               difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']
    return {PATH: {'before': BEFORE, 'after': AFTER, 'reverse': reverse,
                   'source': {'before_commit': BASE, 'change_commit': '5c579d2',
                              'derivation': 'exact Git blobs; named reference-body transfer fix'}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    revision = capture(lambda commit, path: subprocess.check_output(
        ['git', 'show', commit+':'+path], cwd=ROOT), lambda path: (ROOT/path).read_bytes())
    args.output.write_bytes((json.dumps(revision, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print('Captured exact reference-body revision; native pins remain unchanged')


if __name__ == '__main__':
    main()
