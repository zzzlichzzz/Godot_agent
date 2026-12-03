"""Physical capture inputs stay distinct from unadapted host policy semantics."""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import os
import shutil
from types import SimpleNamespace

import pytest

from tests.py.project import operations, security_input_capture as capture
from tests.py.project import security_path_capture as metadata
from tests.py.project import test_project_tools_security as reference
from tests.py.project.observations import FIXTURES, snapshot


ROWS = [row for row in reference.ROWS if row['id'] in capture.CAPTURE_IDS]
ALIAS_ROWS = [row for row in ROWS if row['id'] in capture.ALIASES]
NUL_ROW = next(row for row in ROWS if row['id'] == capture.NUL_ID)


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
def test_complete_frozen_security_assertion_keeps_all_payload(row, tmp_path):
    reference.test_project_security_corpus(row, tmp_path)
    record = reference.load(row)
    assert snapshot(tmp_path / 'sandbox') == record['expected']['before']


@pytest.mark.parametrize('row', ALIAS_ROWS, ids=lambda row: row['id'])
def test_aliases_are_genuine_relative_same_file_and_restore_exactly(row, tmp_path):
    root = tmp_path / 'project'
    shutil.copytree(FIXTURES / 'core', root)
    before = snapshot(tmp_path)
    pairs = capture.ALIASES[row['id']]
    existed = [(root / alias).exists() for alias, _ in pairs]
    trace = []
    with capture._physical_aliases(root, pairs, trace):
        for (alias_text, target_text), original in zip(pairs, existed):
            alias, target = root / alias_text, root / target_text
            assert alias.samefile(target) and alias.resolve() == target.resolve()
            if not original:
                assert alias.is_symlink() and not alias.readlink().is_absolute()
        assert [event['status'] for event in trace] == [
            'existing' if original else 'created' for original in existed]
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize('mode', ['missing', 'conflict', 'directory'])
def test_alias_preparation_refuses_without_overwrite(tmp_path, mode):
    root = tmp_path / 'project'
    root.mkdir()
    target, alias = root / 'target', root / 'alias'
    if mode != 'missing': target.write_bytes(b'original target\r\n')
    if mode == 'conflict': alias.write_bytes(b'foreign alias\n')
    if mode == 'directory':
        # A genuine conflicting directory also cannot be replaced by a link.
        alias.mkdir()
    before = snapshot(tmp_path)
    with pytest.raises(ValueError):
        with capture._physical_aliases(root, (('alias', 'target'),), []):
            pytest.fail('unsafe alias was accepted')
    assert snapshot(tmp_path) == before


def test_cleanup_continues_after_foreign_replacement_without_deleting_it(tmp_path):
    """Unit fault injection; the parametrized tests above prove real link IO."""
    targets = [tmp_path / name for name in ('a', 'b')]
    for target in targets: target.write_bytes(b'original target')

    class Alias:
        def __init__(self, target): self.target, self.alive, self.inode = target, False, 1
        def exists(self): return self.alive
        def is_symlink(self): return self.alive
        def resolve(self): return self.target.resolve()
        def samefile(self, target): return self.target.samefile(target)
        def symlink_to(self, *args, **kwargs): self.alive = True
        def lstat(self): return SimpleNamespace(st_dev=1, st_ino=self.inode)
        def unlink(self): self.alive = False
        @property
        def parent(self): return tmp_path

    aliases = {'A': Alias(targets[0]), 'B': Alias(targets[1])}

    class Root:
        def __fspath__(self): return str(tmp_path)
        def __truediv__(self, name): return aliases[name] if name in aliases else tmp_path / name

    with pytest.raises(ValueError, match='changed before cleanup'):
        with capture._physical_aliases(Root(), (('A', 'a'), ('B', 'b')), []):
            aliases['B'].inode += 1  # Another writer now owns this entry.
    assert aliases['B'].alive is True
    assert aliases['A'].alive is False
    assert [target.read_bytes() for target in targets] == [b'original target'] * 2


@pytest.mark.parametrize('identifier', ['security-025-settings-valid-00', 'security-102-mixed-case'])
def test_operation_failure_removes_only_owned_aliases(tmp_path, monkeypatch, identifier):
    row = next(row for row in ROWS if row['id'] == identifier)
    record = reference.load(row)
    genuine = operations.run_operation

    def fail(modules, case, root, sandbox):
        for alias, target in capture.ALIASES[identifier]:
            assert (root / alias).samefile(root / target)
        raise OSError('controlled_capture_operation_failure')

    monkeypatch.setattr(operations, 'run_operation', fail)
    sandbox = tmp_path / 'sandbox'
    with capture.captured_security_inputs(row, record, sandbox):
        actual = reference.observe(record['input'], sandbox)
    assert actual['result']['error'] == 'OSError'
    assert actual['result']['message'] == 'controlled_capture_operation_failure'
    assert actual['before'] == actual['after'] == snapshot(sandbox)
    assert operations.run_operation is fail and fail is not genuine


@pytest.mark.parametrize('mode', ['id', 'input', 'boolean_type', 'expected', 'row_pin'])
def test_changed_identity_input_or_answer_is_rejected_before_effect(tmp_path, mode):
    row, record = deepcopy(NUL_ROW), reference.load(NUL_ROW)
    if mode == 'id': row['id'] = 'security-999-unknown'
    elif mode == 'input': record['input']['path'] = 'res://src/public.gd'
    elif mode == 'boolean_type': record['expected']['result']['read'] = 0
    elif mode == 'expected': record['expected']['result']['read'] = True
    else: row['sha256'] = '0' * 64
    before, original = snapshot(tmp_path), operations.run_operation
    with pytest.raises(ValueError):
        with capture.captured_security_inputs(row, record, tmp_path / 'sandbox'):
            pytest.fail('changed capture accepted')
    assert snapshot(tmp_path) == before and operations.run_operation is original


@pytest.mark.parametrize('mode', ['record_bytes', 'manifest'])
def test_complete_disk_provenance_is_required(tmp_path, monkeypatch, mode):
    corpus = tmp_path / 'corpus'
    corpus.mkdir()
    row, record = deepcopy(NUL_ROW), reference.load(NUL_ROW)
    for name in ('manifest.json', row['file']):
        shutil.copyfile(metadata.CORPUS / name, corpus / name)
    target = corpus / (row['file'] if mode == 'record_bytes' else 'manifest.json')
    target.write_bytes(target.read_bytes() + b'\n')
    monkeypatch.setattr(metadata, 'CORPUS', corpus)
    before = snapshot(tmp_path)
    with pytest.raises(ValueError):
        with capture.captured_security_inputs(row, record, tmp_path / 'sandbox'):
            pytest.fail('changed disk provenance accepted')
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize('mode', ['existing', 'repository', 'ancestor', 'missing_call', 'wrong_call'])
def test_sandbox_and_single_invocation_are_owned(tmp_path, mode):
    row, record = NUL_ROW, reference.load(NUL_ROW)
    sandbox = {'existing': tmp_path, 'repository': capture.REPOSITORY / 'not-created',
               'ancestor': capture.REPOSITORY.parent}.get(mode, tmp_path / 'sandbox')
    before, original = snapshot(tmp_path), operations.run_operation
    with pytest.raises(ValueError):
        with capture.captured_security_inputs(row, record, sandbox):
            if mode == 'wrong_call':
                operations.run_operation({}, {'kind': 'path', 'path': 'wrong'}, sandbox / 'project', sandbox)
    assert snapshot(tmp_path) == before and operations.run_operation is original


def test_unknown_valid_record_and_mutated_post_entry_input_fail_closed(tmp_path):
    ordinary = next(row for row in reference.ROWS if row['id'] == 'security-001-project-valid-00')
    with pytest.raises(ValueError):
        with capture.captured_security_inputs(ordinary, reference.load(ordinary), tmp_path / 'unknown'):
            pytest.fail('undeclared record accepted')
    record, sandbox = reference.load(NUL_ROW), tmp_path / 'sandbox'
    with capture.captured_security_inputs(NUL_ROW, record, sandbox):
        record['input']['path'] = 'res://src/public.gd'
        with pytest.raises(ValueError):
            operations.run_operation({}, record['input'], sandbox / 'project', sandbox)
        # The single accepted input remains the immutable validated original.
        record = reference.load(NUL_ROW)
        actual = reference.observe(record['input'], sandbox)
    assert actual['result']['classification']['kind'] == 'invalid'
    assert actual['before'] == actual['after']


def test_repeated_operation_is_rejected_and_binding_restored(tmp_path):
    sandbox, record = tmp_path / 'sandbox', reference.load(NUL_ROW)
    original = operations.run_operation
    with capture.captured_security_inputs(NUL_ROW, record, sandbox):
        actual = reference.observe(record['input'], sandbox)
        with pytest.raises(ValueError):
            operations.run_operation({}, record['input'], sandbox / 'project', sandbox)
    assert operations.run_operation is original and actual['before'] == actual['after']


@pytest.mark.parametrize('mode', ['changed_path', 'strict', 'repeated'])
def test_legacy_nul_port_accepts_only_one_exact_call(tmp_path, mode):
    expected = os.path.join(str(tmp_path / 'project'), 'src/\x00bad.gd')
    port = capture._NulPath(os.path, expected)
    assert port.realpath(str(tmp_path)) == os.path.realpath(tmp_path)
    if mode == 'repeated': assert port.realpath(expected) == os.path.normpath(expected)
    with pytest.raises(ValueError):
        if mode == 'changed_path': port.realpath(expected + 'other')
        elif mode == 'strict': port.realpath(expected, strict=True)
        else: port.realpath(expected)


def test_nul_capture_does_not_replace_classifier_or_permission_answers(tmp_path, monkeypatch):
    namespace = reference.observe.__globals__
    genuine_references = namespace['references']
    rejected = []

    class PosixNulPath:
        def __init__(self, genuine): self.genuine = genuine
        def __getattr__(self, name): return getattr(self.genuine, name)
        def realpath(self, value, *args, **kwargs):
            if '\x00' in os.fsdecode(value):
                rejected.append(str(value))
                raise ValueError('embedded null byte')
            return self.genuine.realpath(value, *args, **kwargs)

    @contextmanager
    def references(*args, **kwargs):
        with genuine_references(*args, **kwargs) as modules:
            tools = modules['project_tools']
            with monkeypatch.context() as local:
                local.setattr(tools, 'os', capture._OSView(tools.os, PosixNulPath(tools.os.path)))
                yield modules

    monkeypatch.setitem(namespace, 'references', references)
    record = reference.load(NUL_ROW)
    raw = reference.observe(record['input'], tmp_path / 'unadapted')
    assert raw['result']['resolve'] == {'error': 'ValueError', 'message': 'embedded null byte'}
    assert raw['result']['classification']['kind'] == 'invalid'
    assert (raw['result']['read'], raw['result']['write'], raw['result']['reference']) == (False,) * 3
    assert len(rejected) == 1
    reference.test_project_security_corpus(NUL_ROW, tmp_path / 'captured')
    assert len(rejected) == 1  # Only the declared OS input was adapted.


def test_registry_and_workflow_retain_all_security_checks():
    assert len(capture.ALIASES) == 27 and len(capture.CAPTURE_IDS) == 28
    assert set(row['id'] for row in ROWS) == capture.CAPTURE_IDS
    for row in ROWS:
        record = reference.load(row)
        assert record['input']['kind'] == 'path'
        assert hashlib.sha256((metadata.CORPUS / row['file']).read_bytes()).hexdigest() == row['sha256']
    workflow = (capture.REPOSITORY / '.github/workflows/verification.yml').read_text('utf-8')
    for name in ('test_security_input_capture.py', 'test_security_path_capture.py', 'test_project_tools_security.py'):
        assert '--test tests/py/project/' + name in workflow
