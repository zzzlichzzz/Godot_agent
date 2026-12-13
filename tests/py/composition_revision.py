"""Keep earlier inventory/bootstrap proofs verifiable after the D130 composition change."""
import hashlib
import json
from pathlib import Path
from tests.py.python_maintenance import before_maintenance

ROOT = Path(__file__).resolve().parents[2]


def before_capture_extension(path, raw):
    """Reverse only the reviewed additive resource-capture regression tests.

    Both endpoints are byte-pinned. The original D130 and D81 proofs below
    remain unchanged, while the added tests execute in the current suite.
    """
    if path != 'tests/py/integration/test_resource_ops.py':
        return raw
    if [len(raw), hashlib.sha256(raw).hexdigest()] != [
        6040, 'b4db2970ec0a12a7299d758b4a2a346de2f03235c9a9a1d8d50cf357e908a88a',
    ]:
        raise ValueError('Unreviewed capture-test source endpoint: ' + path)
    lines = raw.decode('utf-8').splitlines(keepends=True)
    for start, end in ((19, 89), (5, 6), (3, 4)):
        del lines[start:end]
    previous = ''.join(lines).encode('utf-8')
    if [len(previous), hashlib.sha256(previous).hexdigest()] != [
        2772, 'f54369c808f08961679daf3639e303348f256cf6864c3112efa918da0657fbef',
    ]:
        raise ValueError('Historical capture-test preimage drifted: ' + path)
    return previous


def before_classdb_checks(path, raw):
    """Undo only c0105711's three test edits for the historical inventory."""
    if path != 'tests/py/integration/test_verify.py':
        return raw
    if (len(raw), hashlib.sha256(raw).hexdigest()) != (
        6749, 'd7b7a77578cdfd5a66f1df929579638941c05535c0e19bfaa6cb2e1b8afd838e',
    ):
        raise ValueError('Unreviewed ClassDB-test source endpoint: ' + path)
    previous = raw.replace(b'from tools.corpus_replay import api_snapshot_expected\n', b'', 1)
    previous = previous.replace(b'assert actual == api_snapshot_expected(case)\n',
                                b"assert actual == case['expect']\n", 1)
    previous = previous.replace(b"    assert result.get('cache_version') == ('fixture' if snapshots else None)\n", b'', 1)
    if (len(previous), hashlib.sha256(previous).hexdigest()) != (
        6605, '0d3e6cfb2fa5fc0dbaef3b16cd4852231101e3f85d17068a031ab926fbcb6b55',
    ):
        raise ValueError('Historical ClassDB-test preimage drifted: ' + path)
    return previous


def before_d130(path):
    raw = before_classdb_checks(path, (ROOT / path).read_bytes())
    raw = before_capture_extension(path, raw)
    raw = before_maintenance(path, raw)
    revisions = json.loads((ROOT / 'fixtures/corpus/runtime/d130_revision.json').read_bytes())
    if path not in revisions:
        return raw
    spec = revisions[path]
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == spec['after'], path
    lines = raw.decode('utf-8').splitlines(keepends=True)
    for start, end, previous in reversed(spec['reverse']):
        lines[start:end] = [previous]
    raw = ''.join(lines).encode('utf-8')
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == spec['before'], path
    return raw
