"""Independent native index input/wire proofs, not an output-order oracle."""
import ast
import hashlib
import json
import os
from pathlib import Path
import posixpath
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
NATIVE = ROOT / 'python/substrate/context/ml_project_index.py'


def native_builder(walk, limit=100):
    from tests.py.python_maintenance import before_maintenance
    raw = before_maintenance('python/substrate/context/ml_project_index.py', NATIVE.read_bytes())
    assert len(raw) == 65753
    assert hashlib.sha256(raw).hexdigest() == '2f7694a91a48e294d40b70ada35feec355c16c7f2889d492900a5ff3839a18cb'
    node = next(n for n in ast.parse(raw).body
                if isinstance(n, ast.FunctionDef) and n.name == '_build_index_locked')
    saved = []
    namespace = {
        'os': SimpleNamespace(path=posixpath, sep='/', walk=walk),
        'can_read_project_path': lambda *a: True, 'SKIP_DIRS': set(),
        'EXTS': {'.gd'}, 'MAX_FILES': limit, 'MAX_SYMBOLS': 400,
        '_ext_priority': lambda path: 0,
        '_read_index_raw': lambda root: {},
        '_reuse_or_build': lambda root, rel, previous: {'path': rel},
        'time': SimpleNamespace(time=lambda: 1000.0),
        '_save': lambda root, data: saved.append(data),
        '_refresh_semantic_index': lambda *a: None,
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(NATIVE), 'exec'), namespace)
    namespace['_build_index_locked']('/capture/project')
    return saved[0]


def reverse_walk(root, *args, **kwargs):
    directories = ['z', 'a']
    yield root, directories, []
    for name in directories:
        yield root + '/' + name, [], ['z.gd', 'a.gd']


def test_original_writer_preserves_given_order_and_limit():
    data = native_builder(reverse_walk, limit=2)
    assert [row['path'] for row in data['files']] == ['z/z.gd', 'z/a.gd']
    assert data['truncated'] is True and data['skipped_files'] == 2


@pytest.mark.parametrize('limit,expected', [
    (100, ['a/a.gd', 'a/z.gd', 'z/a.gd', 'z/z.gd']),
    (2, ['a/a.gd', 'a/z.gd']),
])
def test_capture_order_is_input_to_original_writer(limit, expected):
    from tests.py.context.index_capture import capture_walk
    data = native_builder(lambda *a, **k: capture_walk(reverse_walk, *a, **k), limit)
    assert [row['path'] for row in data['files']] == expected


def test_capture_walk_keeps_real_pruning(tmp_path):
    from tests.py.context.index_capture import capture_walk
    for name in ('blocked', 'allowed'):
        (tmp_path / name).mkdir()
        (tmp_path / name / 'sentinel.gd').write_bytes(b'untouched')
    found = []
    for base, directories, files in capture_walk(os.walk, str(tmp_path)):
        directories[:] = [name for name in directories if name != 'blocked']
        found.append(Path(base).relative_to(tmp_path).as_posix())
    assert found == ['.', 'allowed']
    assert (tmp_path / 'blocked/sentinel.gd').read_bytes() == b'untouched'


def test_reference_model_does_not_replace_stdlib(tmp_path):
    from tests.py.context.observations import references
    original = os.walk
    with references(tmp_path) as subjects:
        assert os.walk is original
        assert subjects['guard'].os is os
        assert subjects['index'].os is not os
        assert subjects['index'].os.path is os.path
    assert os.walk is original


def test_index_view_retains_late_walk_tracing(monkeypatch):
    from tests.py.context.index_capture import captured_index_inputs
    owner = SimpleNamespace(os=os)
    calls = []
    def traced(root, **kwargs):
        calls.append((root, kwargs))
        yield root, [], ['z.gd', 'a.gd']
    with captured_index_inputs(owner):
        with monkeypatch.context() as local:
            local.setattr(os, 'walk', traced)
            assert list(owner.os.walk('/capture')) == [('/capture', [], ['a.gd', 'z.gd'])]
    assert len(calls) == 1 and calls[0][0] == '/capture'
    assert owner.os is os


@pytest.mark.parametrize('name', ['literal\\name.gd', b'bytes.gd'])
def test_enumeration_refuses_foreign_names(name):
    from tests.py.context.index_capture import capture_walk
    def walk(root, **kwargs):
        yield root, [], [name]
    with pytest.raises(ValueError, match='dialect'):
        list(capture_walk(walk, '/capture'))


def test_push_keeps_complete_context_reference_coverage():
    quick = (ROOT / '.github/workflows/verification.yml').read_text('utf-8').split('  full-linux:', 1)[0]
    assert '--test tests/py/context/test_index_capture.py\n' in quick
    assert '--test tests/py/context/test_librarian_corpus.py\n' in quick
    assert '--deselect' not in quick and '--ignore' not in quick


@pytest.mark.parametrize('separator', ['/', '\\'])
def test_root_wire_transport_is_reversible_and_payload_exact(separator):
    from tests.py.context.index_capture import transport_index_bytes
    root = '/capture' + separator + 'project'
    # Deliberately non-default spacing and payload mentioning the real root.
    raw = ('{"built":1000, "root" : ' + json.dumps(root) +
           ', "files": [{"path":"z.gd","payload":' + json.dumps(root) + '}]}').encode()
    before = raw
    captured = transport_index_bytes(raw, '/capture', separator=separator)
    expected = raw.replace(('"root" : ' + json.dumps(root)).encode(),
                           ('"root" : ' + json.dumps('/capture\\project')).encode(), 1)
    assert captured == expected and raw == before
    assert transport_index_bytes(captured, '/capture', separator='\\',
                                 target_separator=separator) == before


@pytest.mark.parametrize('raw', [
    b'{"root":"/foreign/project","files":[]}',
    b'{"root":"/capture/project","root":"/capture/project","files":[]}',
    b'{"root":"/capture/project","files":[],"nested":{"root":"/capture/project"}}',
    b'{"root":"/capture/project"}', b'not json',
])
def test_root_wire_refuses_unexpected_inputs(raw):
    from tests.py.context.index_capture import transport_index_bytes
    with pytest.raises(ValueError):
        transport_index_bytes(raw, '/capture', separator='/')


def test_index_record_transport_preserves_order_and_input():
    from tests.py.context.index_capture import transport_index_record
    record = {'root': '/capture/project', 'files': [{'path': 'z.gd'}, {'path': 'a.gd'}]}
    before = json.dumps(record)
    observed = transport_index_record(record, '/capture', separator='/')
    assert observed == {'root': '/capture\\project', 'files': record['files']}
    assert list(observed) == list(record)
    assert json.dumps(record) == before


def test_ordinary_project_index_lookalike_stays_raw(tmp_path):
    from tests.py.context.observations import state, normalize
    folder = tmp_path / 'project/minilich_brain'
    folder.mkdir(parents=True)
    raw = json.dumps({'root': str(tmp_path / 'project'), 'files': []}).encode()
    (folder / 'project_index.json').write_bytes(raw)
    assert state(tmp_path / 'project', tmp_path)['files']['minilich_brain/project_index.json'] == normalize(raw, tmp_path)
