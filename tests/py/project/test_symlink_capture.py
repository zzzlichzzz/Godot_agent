"""Frozen missing-privilege input is distinct from genuine host link authority."""
from copy import deepcopy
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from tests.py.project.observations import FIXTURES, cases, load, references, snapshot


def capture():
    row = next(row for row in cases('security')
               if row['id'] == 'security-126-symbolic-link-capability')
    return row, load(row)


def test_security_126_reproduces_capture_before_host_symlink(tmp_path, monkeypatch):
    from tests.py.project import operations
    from tests.py.project.test_project_tools_security import test_project_security_corpus as run
    calls = []

    def different_host(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError('unadapted host symlink privilege differs from capture')

    monkeypatch.setattr(operations, 'os', SimpleNamespace(symlink=different_host))
    row, _ = capture()
    run(row, tmp_path)
    assert calls == []


@pytest.mark.parametrize('field', ['row_id', 'row_hash', 'record_id', 'input', 'fixture'])
def test_capture_rejects_unknown_or_changed_identity_without_effects(tmp_path, field):
    from tests.py.project.capability_capture import captured_symlink_privilege
    row, record = capture()
    row, record = deepcopy(row), deepcopy(record)
    if field == 'row_id':
        row['id'] += '-unknown'
    elif field == 'row_hash':
        row['sha256'] = '0' * 64
    elif field == 'record_id':
        record['id'] += '-unknown'
    elif field == 'input':
        record['input']['kind'] = 'path'
    else:
        record['input']['fixture'] = 'blank'
    before = snapshot(tmp_path)
    with pytest.raises(ValueError):
        with captured_symlink_privilege(row, record, tmp_path / 'sandbox'):
            pytest.fail('unexpected capture identity accepted')
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize('changed', ['record_bytes', 'manifest_platform'])
def test_capture_checks_pinned_disk_provenance(tmp_path, monkeypatch, changed):
    from tests.py.project import capability_capture as adapter, operations
    row, record = capture()
    corpus = tmp_path / 'capture'
    corpus.mkdir()
    for name in ('manifest.json', row['file']):
        shutil.copyfile(adapter.CORPUS / name, corpus / name)
    target = corpus / (row['file'] if changed == 'record_bytes' else 'manifest.json')
    raw = target.read_bytes()
    target.write_bytes(raw + b' ' if changed == 'record_bytes'
                       else raw.replace(b'"platform": "nt"', b'"platform": "posix"'))
    assert target.read_bytes() != raw
    monkeypatch.setattr(adapter, 'CORPUS', corpus)
    original = operations.os
    before = snapshot(tmp_path)
    with pytest.raises(ValueError):
        with adapter.captured_symlink_privilege(row, record, tmp_path / 'sandbox'):
            pytest.fail('changed frozen provenance accepted')
    assert operations.os is original and snapshot(tmp_path) == before


def prepared(tmp_path):
    sandbox = tmp_path / 'sandbox'
    (sandbox / 'project/src').mkdir(parents=True)
    return sandbox


def test_capture_is_scoped_restored_and_only_accepts_one_exact_call(tmp_path):
    from tests.py.project import operations
    from tests.py.project.capability_capture import captured_symlink_privilege
    row, record = capture()
    sandbox = prepared(tmp_path)
    original = operations.os
    native_symlink = os.symlink
    before = snapshot(sandbox)
    with captured_symlink_privilege(row, record, sandbox):
        assert os.symlink is native_symlink
        with pytest.raises(OSError) as caught:
            operations.os.symlink(sandbox / 'project/src', sandbox / 'project/symbolic_link',
                                  target_is_directory=True)
        assert type(caught.value) is OSError
        assert caught.value.errno == 22 and caught.value.winerror == 1314
        with pytest.raises(ValueError, match='once'):
            operations.os.symlink(sandbox / 'project/src', sandbox / 'project/symbolic_link',
                                  target_is_directory=True)
    assert operations.os is original and os.symlink is native_symlink
    assert snapshot(sandbox) == before


@pytest.mark.parametrize('wrong', ['source', 'destination', 'directory', 'occupied'])
def test_capture_rejects_unexpected_call_without_effects(tmp_path, wrong):
    from tests.py.project import operations
    from tests.py.project.capability_capture import captured_symlink_privilege
    row, record = capture()
    sandbox = prepared(tmp_path)
    source, destination = sandbox / 'project/src', sandbox / 'project/symbolic_link'
    directory = True
    if wrong == 'source':
        source = sandbox / 'project'
    elif wrong == 'destination':
        destination = sandbox / 'other'
    elif wrong == 'directory':
        directory = False
    else:
        destination.write_bytes(b'foreign bytes\r\n')
    before = snapshot(sandbox)
    with captured_symlink_privilege(row, record, sandbox):
        with pytest.raises(ValueError):
            operations.os.symlink(source, destination, target_is_directory=directory)
    assert snapshot(sandbox) == before


def test_real_host_symlink_capability_and_containment(tmp_path, request):
    sandbox = tmp_path / 'sandbox'
    sandbox.mkdir()
    root = sandbox / 'project'
    shutil.copytree(FIXTURES / 'core', root)
    outside = sandbox / 'outside'
    outside.mkdir()
    (outside / 'private.gd').write_bytes(b'foreign bytes\r\n')
    before = snapshot(sandbox)
    targets = [('safe', root / 'src', 'public.gd', True),
               ('outside', outside, 'private.gd', False),
               ('history', root / '.agent_history', 'private.gd', False),
               ('agent', root / 'Addons/RenamedWrapper/core', 'agent.gd', False),
               ('addon', root / 'Addons/other', 'tool.gd', False)]
    with references(sandbox) as modules:
        tools = modules['project_tools']
        flags = {'addon_dir': str(root / 'Addons/RenamedWrapper/core')}
        for name, target, leaf, permitted in targets:
            link = root / ('alias_' + name)
            try:
                os.symlink(target, link, target_is_directory=True)
            except OSError as error:
                assert os.name == 'nt' and error.winerror == 1314 and error.errno == 22
                assert not os.path.lexists(link) and snapshot(sandbox) == before
                request.node.user_properties.append(('host_symlink_capability', 'denied:WinError1314'))
                return  # Explicit capability observation, not a successful containment proof.
            try:
                assert link.is_symlink() and os.path.samefile(link, target)
                linked = snapshot(sandbox)
                path = 'res://' + link.name + '/' + leaf
                for access in (tools.can_read_project_path, tools.can_write_project_path,
                               tools.can_reference_project_path):
                    assert access(path, str(root), **flags) is permitted
                if permitted:
                    resolved = tools._resolve_safe_path(str(root), path)
                    assert Path(resolved).samefile(target / leaf)
                    assert tools.policy_read_project_file(str(root), path, **flags) == (
                        tools.read_project_file(str(root), 'res://src/' + leaf))
                else:
                    with pytest.raises(ValueError, match='политикой доступа'):
                        tools.policy_read_project_file(str(root), path, **flags)
                assert snapshot(sandbox) == linked
            finally:
                link.unlink()
            assert snapshot(sandbox) == before
    request.node.user_properties.append(('host_symlink_capability', 'created:5;containment:verified'))
