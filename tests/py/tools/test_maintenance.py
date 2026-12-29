"""Check maintenance tooling without running Godot or relying on local Actions artifacts."""
import io
import json
import tarfile
from types import SimpleNamespace

import pytest

from tools import maintenance_reads as reads, maintenance_scope as scope, patch_evidence as proof


def test_scope_includes_changed_targets_declared_owners_and_shared_consumers():
    plan = scope.suggest(['python/modules/context/ask/app.py', 'contract/capabilities/ask.json',
                          'python/channels/http/session.py', 'python/substrate/fs/godot_io.py',
                          'tests/py/tools/test_maintenance.py', 'docs/PROGRESS.md'])
    assert plan['gaps'] == []
    assert plan['modules'] == ['assistant.write', 'context.ask', 'editing.file_refactor', 'project_text.search']
    options = scope.reviewed(plan, ['assistant.write'], ['tests/py/tools/test_maintenance.py'], [])
    assert len(set(options)) == len(options)
    for path in ('tools/test_maintenance', 'live/test_chat_scene_lint', 'live/test_mcp_file_rename',
                 'final_t1/test_final_package_docs', 'integration/test_godot_io_recovery'):
        assert '--test=tests/py/' + path + '.py' in options
    assert '--module=context.ask' in options
    for _, targets in scope.BOUNDARIES.values():
        for target in targets:
            assert (scope.ROOT / f'tests/py/{target}.py').is_file()


def test_unmapped_deleted_or_unknown_targets_cannot_silently_pass():
    gaps = ['python/kernel/errors.py', 'tests/py/deleted_test.py']
    plan = scope.suggest(gaps)
    assert plan['gaps'] == gaps
    test = 'tests/py/tools/test_verification_profiles.py'
    for owners, tests, covered in [([], [], gaps), ([], [test], gaps[:1]), ([], [test], []),
                                   (['missing.unknown'], [test], gaps), ([], ['--help'], gaps),
                                   ([], ['tests/py/../../RULES.md'], gaps), ([], ['tests/py/missing.py'], gaps)]:
        with pytest.raises(ValueError):
            scope.reviewed(plan, owners, tests, covered)
    assert scope.reviewed(plan, [], [test], gaps) == ['--test=' + test]
    with pytest.raises(ValueError, match='empty'):
        scope.reviewed(scope.suggest([]), [], [], [])


def test_run_requires_review_and_forwards_quick_exit_code(monkeypatch):
    monkeypatch.setattr(scope, 'changed', lambda base: ['python/kernel/errors.py'])
    test = 'tests/py/tools/test_maintenance.py'
    calls = []
    monkeypatch.setattr(scope.verify, 'main', lambda args: calls.append(args) or 1)
    argv = ['scope', '--test', test, '--run']
    monkeypatch.setattr(scope.sys, 'argv', argv)
    with pytest.raises(SystemExit):
        scope.main()
    assert not calls
    argv.extend(['--covered', 'python/kernel/errors.py'])
    assert scope.main() == 1 and calls == [['quick', '--test=' + test]]


def test_probe_restores_project_and_rejects_stale_answers(tmp_path):
    game = tmp_path/'game'
    file = reads.fixture(game)
    assert reads.digest(game) == reads.CORPUS
    answer = dict(isError=False, content=[dict(text=json.dumps(dict(ok=True, result='logic00.gd logic01.gd')))])
    steps = []
    for step, original in reads.stages(file, 1):
        steps.append(step)
        if original:
            reads.check_reply('ask', answer, True)
        else:
            with pytest.raises(ValueError, match='stale'):
                reads.check_reply('ask', answer, False)
    assert steps == ['cold', 'repeat', 'same_stamp', 'removed', 'restored']
    assert reads.digest(game) == reads.CORPUS
    with pytest.raises(ValueError, match='repeats'):
        reads.compare(tmp_path, tmp_path, 0)


SELECTION = dict(modules=['context.ask'], tests=['tests/py/tools/test_maintenance.py'], artifacts=['linux', 'windows'])
SOURCE = dict(commit='a'*40, source_sha256='b'*64)
BEHAVIOR = 'c'*64
PAYLOAD = b'\x7fELFtest'
HASH = proof.sha(PAYLOAD)


def report():
    names = [name for name, _ in proof.verify.selfcheck.STATIC_CHECKS]
    names += proof.verify.patch_check_names(SimpleNamespace(module=SELECTION['modules'], test=SELECTION['tests']))
    checks = [dict(name=n, status='ok', detail='checked', seconds=1) for n in names]
    checks[-1]['detail'] = '2 случаев, без ошибок и пропусков'
    return dict(platform='linux', profile='patch', phase='all', status='ok', source=SOURCE, patch_complete=True,
                patch_behavior_sha256=BEHAVIOR, selection=SELECTION, native_server_sha256=HASH, checks=checks,
                environment=dict(platform='linux', tools=dict(GODOT_AGENT_TEST_SERVER_EXE=dict(file_sha256=HASH))),
                reused=None)


def validate(row, count=2, previous=None):
    proof.validate(json.dumps(row), 'linux', SOURCE, BEHAVIOR, SELECTION, count, HASH, previous)


@pytest.mark.parametrize('field,value', [('patch_complete', False), ('phase', 'offline'), ('profile', 'quick'),
    ('status', 'needs_live'), ('platform', 'win32'), ('source', dict(SOURCE, commit='d'*40)),
    ('selection', dict(SELECTION, tests=[])), ('patch_behavior_sha256', 'wrong'), ('native_server_sha256', 'wrong')])
def test_mismatched_patch_cannot_pass(field, value):
    row = report()
    validate(row)
    row[field] = value
    with pytest.raises(ValueError):
        validate(row)


def test_checks_must_match_exactly_and_be_complete():
    for count in (0, 1, 12):
        with pytest.raises(ValueError):
            validate(report(), count)
    for check in (0, -1, -2):
        row = report()
        row['checks'][check]['status'] = 'needs_live'
        with pytest.raises(ValueError):
            validate(row)
        del row['checks'][check]
        with pytest.raises(ValueError):
            validate(row)
    row = report()
    row['checks'].append(row['checks'][-1])
    with pytest.raises(ValueError):
        validate(row)


def test_reuse_requires_same_environment_checks_and_original_bytes():
    raw = json.dumps(report()).encode()
    row = report()
    checks = row['checks'][len(proof.verify.selfcheck.STATIC_CHECKS):]
    for item in checks:
        item.update(detail=f"reused from {SOURCE['commit']} ({item['detail']})", seconds=0)
    row['reused'] = dict(source_commit=SOURCE['commit'], sha256=proof.sha(raw), checks=[c['name'] for c in checks])
    validate(row, previous=raw)
    with pytest.raises(ValueError):
        validate(row, previous=raw + b'\n')
    with pytest.raises(ValueError):
        validate(dict(row, environment=dict(row['environment'], os='changed')), previous=raw)
    checks[-1]['detail'] = 'reused'
    with pytest.raises(ValueError):
        validate(row, previous=raw)


@pytest.mark.parametrize('platform,mode', [('windows', b'100644'), ('linux', b'100755')])
def test_installed_and_committed_servers_must_match(tmp_path, monkeypatch, platform, mode):
    monkeypatch.setattr(proof, 'ROOT', tmp_path)
    server = tmp_path/proof.SERVERS[platform]
    server.parent.mkdir(parents=True)
    server.write_bytes(PAYLOAD)
    git = {'ls-tree': mode, 'show': PAYLOAD}
    monkeypatch.setattr(proof, 'git', lambda command, *args: git[command])
    proof.installed(platform, PAYLOAD, True)
    with pytest.raises(ValueError, match='installed'):
        proof.installed(platform, PAYLOAD+b'changed', False)
    for key in git:
        old = git[key]
        git[key] = b'changed'
        with pytest.raises(ValueError, match='Git'):
            proof.installed(platform, PAYLOAD, True)
        git[key] = old


@pytest.mark.parametrize('fault', ['checksum', 'mode', 'link', 'extra', 'path', 'signature', None])
def test_only_the_single_expected_linux_binary_is_accepted(tmp_path, fault):
    package = tmp_path/'linux-x86_64-server'
    package.mkdir()
    archive = package/'godot-agent-linux-x86_64.tar.gz'
    with tarfile.open(archive, 'w:gz') as tar:
        entry = tarfile.TarInfo('other' if fault == 'path' else proof.SERVERS['linux'])
        entry.size = len(PAYLOAD)
        entry.mode = 0o644 if fault == 'mode' else 0o755
        if fault == 'link':
            entry.type = tarfile.SYMTYPE
        tar.addfile(entry, io.BytesIO(b'X'*entry.size if fault == 'signature' else PAYLOAD))
        if fault == 'extra':
            tar.addfile(tarfile.TarInfo('unexpected'))
    checksum = HASH if fault == 'checksum' else proof.sha(archive.read_bytes())
    (package/'SHA256SUMS').write_text(checksum + '  ' + archive.name, encoding='ascii')
    if fault:
        with pytest.raises(ValueError):
            proof.candidate(tmp_path, 'linux')
    else:
        assert proof.candidate(tmp_path, 'linux') == PAYLOAD
