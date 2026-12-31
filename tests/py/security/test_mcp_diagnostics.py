"""Diagnostics consent is bilateral and never implied by local editor access."""
import csv
import hashlib
import os
import time
from types import SimpleNamespace

import pytest

from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy
from python.modules.context.local_editor.app import LocalSection
from python.substrate.editor import dotnet_issues
from python.substrate.editor.local_context import LocalEditorContext


def test_diagnostics_requires_direct_request_and_separate_opt_in(tmp_path, monkeypatch):
    port = LocalEditorContext(tmp_path / 'project', tmp_path / 'state')
    calls = []
    monkeypatch.setattr(port, '_mailbox', lambda: calls.append('mailbox'))
    monkeypatch.delenv('GODOT_AGENT_MCP_DIAGNOSTICS', raising=False)
    with pytest.raises(AppError) as exc:
        port.snapshot('diagnostics')
    assert exc.value.details == {'reason': 'no_module'}
    with port.direct_request(['diagnostics']), pytest.raises(AppError) as exc:
        port.snapshot('diagnostics')
    assert exc.value.details == {'reason': 'diagnostics_disabled'}
    assert not calls
    monkeypatch.setenv('GODOT_AGENT_MCP_DIAGNOSTICS', '1')
    with pytest.raises(AppError) as exc:
        port.snapshot('diagnostics')
    assert exc.value.details == {'reason': 'no_module'} and not calls


@pytest.mark.parametrize('status', ['diagnostics_disabled', 'unsupported_engine', 'no_bridge', 'arbitrary'])
def test_diagnostics_requires_editor_consent_and_supported_engine(status):
    local = SimpleNamespace(snapshot=lambda _section: dict(status=status, items=['must not leak']))
    section = LocalSection('diagnostics')
    section.bind(SimpleNamespace(port=lambda _name: local, path_policy=PathPolicy()))
    assert section.fragment({}) == dict(available=False,
        reason=status if status in ('diagnostics_disabled', 'unsupported_engine') else 'no_bridge')


def test_diagnostics_revision_covers_only_sanitized_public_data():
    data = dict(status='ok', engine_version='4.8.stable', runtime=dict(status='stopped', items=[
        dict(type=1, sequence=1, message='warning', file='res://game.gd', line=2)]))
    local = SimpleNamespace(snapshot=lambda _section: data)
    section = LocalSection('diagnostics')
    section.bind(SimpleNamespace(port=lambda _name: local, path_policy=PathPolicy()))
    first = section.fragment({})
    data['variables'] = {'private': 'never exposed'}
    assert section.fragment(dict(if_revision=dict(diagnostics=first['revision']))) == dict(
        revision=first['revision'], unchanged=True)
    data['runtime']['items'][0]['line'] = 3
    assert section.fragment({})['revision'] != first['revision']


@pytest.fixture
def build(tmp_path, monkeypatch):
    project, profile, state = (tmp_path / name for name in ('Game', 'Godot', 'state'))
    project.mkdir()
    state.mkdir()
    source, owner = project / 'Game.cs', project / 'Game.csproj'
    source.touch()
    owner.touch()
    solution = project / 'Game.slnx'
    solution.touch()
    key = hashlib.md5(str(solution).encode(), usedforsecurity=False).hexdigest()
    report = profile / 'mono' / 'build_logs' / (key + '_Debug') / 'msbuild_issues.csv'
    report.parent.mkdir(parents=True)
    monkeypatch.setattr(dotnet_issues, '_profile', lambda: profile)
    monkeypatch.setenv('GODOT_AGENT_MCP_DIAGNOSTICS', '1')
    metadata = dict(assembly='Game', profile=hashlib.sha256(profile.as_posix().encode()).hexdigest(),
                    since=time.time() - 60)
    reply = dict(status='ok', dotnet=metadata, build=dict(status='report', items=['unsolicited']))
    port = LocalEditorContext(project, state, path_policy=PathPolicy(project, agent_dir=project / 'private'))
    monkeypatch.setattr(port, '_exchange', lambda *args: reply.copy())

    def write(path=source, csproj=owner, count=1):
        with report.open('w', encoding='utf-8-sig', newline='') as stream:
            for i in range(count):
                csv.writer(stream).writerow(['error', path, i+1, 12, 'CS0117', 'Нет метода, "Test"', csproj])

    write()
    with port.direct_request(['diagnostics']):
        yield SimpleNamespace(project=project, report=report, source=source, reply=reply, metadata=metadata,
                              snapshot=lambda: port.snapshot('diagnostics'), write=write)


def test_only_current_project_report_is_read_on_request(build):
    # Use deterministic past timestamps, even on fast or coarse filesystems.
    start = int(time.time()) - 10
    for path in (build.source, build.project / 'Game.csproj'):
        os.utime(path, (start, start))
    build.write(count=34)
    os.utime(build.report, (start + 1, start + 1))
    data = build.snapshot()
    assert 'dotnet' not in data and data['build']['status'] == 'report'
    first_revision = data['build']['revision']
    assert len(first_revision) == 64 and all(c in '0123456789abcdef' for c in first_revision)
    assert data['build']['dropped'] == 2 and len(data['build']['items']) == 32
    assert str(build.report) not in str(data) and str(build.report.stat().st_mtime_ns) not in str(data)
    assert data['build']['items'][-1] == dict(type=0, file='res://Game.cs', line=34, sequence=34,
                                             message='CS0117: Нет метода, "Test"')
    build.reply['build']['revision'] = 'b' * 64
    build.metadata['since'] -= 1
    assert build.snapshot()['build'] == data['build']
    build.write(count=34)
    os.utime(build.report, (start + 2, start + 2))
    repeated = build.snapshot()['build']
    assert repeated['items'] == data['build']['items'] and repeated['dropped'] == data['build']['dropped']
    assert repeated['revision'] != first_revision
    build.write(count=0)
    os.utime(build.report, (start + 3, start + 3))
    empty = build.snapshot()['build']
    assert empty['revision'] != repeated['revision']
    assert empty == dict(items=[], dropped=0, status='report', revision=empty['revision'])
    build.report.unlink()
    assert build.snapshot()['build'] == {'status': 'unavailable'}


def test_disabled_editor_cannot_supply_build_data(build, monkeypatch):
    build.reply['status'] = 'diagnostics_disabled'
    monkeypatch.setattr(dotnet_issues, '_profile', lambda: pytest.fail('unexpected build report access'))
    assert build.snapshot() == {'status': 'diagnostics_disabled'}


@pytest.mark.parametrize('bad', ['old', 'changed', 'owner', 'outside', 'profile', 'oversize', 'utf8',
                                 'malformed', 'linked', 'ambiguous', 'assembly', 'too_many'])
def test_unavailable_dotnet_report_cannot_supply_stale_or_foreign_errors(build, bad):
    if bad == 'old':
        os.utime(build.report, (1, 1))
    elif bad == 'changed':
        later = time.time() + 10
        os.utime(build.source, (later, later))
    elif bad == 'owner':
        build.write(csproj=build.project / 'Other.csproj')
    elif bad == 'outside':
        outside = build.project.parent / 'Other.cs'
        outside.touch()
        build.write(path=outside)
    elif bad == 'profile':
        build.metadata['profile'] = 'other'
    elif bad == 'oversize':
        build.report.write_bytes(b'x' * (128 * 1024 + 1))
    elif bad == 'utf8':
        build.report.write_bytes(b'\xff')
    elif bad == 'malformed':
        with build.report.open('ab') as stream:
            stream.write(b'error,"truncated')
    elif bad == 'linked':
        os.link(build.report, build.project.parent / 'shared.csv')
    elif bad == 'ambiguous':
        (build.project / 'Second.sln').touch()
    elif bad == 'assembly':
        build.metadata['assembly'] = '../Game'
    elif bad == 'too_many':
        build.write(count=513)
    assert build.snapshot()['build'] == {'status': 'unavailable'}


@pytest.mark.parametrize('folder', ['.godot', '.agent_history', 'addons', 'private', '..'])
def test_check_policy_before_access_to_solution_or_source(build, monkeypatch, folder):
    denied = build.project / folder
    original = dotnet_issues.plain

    def checked(path):
        assert not path.is_relative_to(denied), 'accessed a denied path'
        original(path)

    monkeypatch.setattr(dotnet_issues, 'plain', checked)
    build.metadata['directory'] = 'res://' + folder
    assert build.snapshot()['build'] == {'status': 'unavailable'}
    build.metadata['directory'] = ''
    build.write(path=denied / 'Hidden.cs')
    assert build.snapshot()['build'] == {'status': 'unavailable'}
