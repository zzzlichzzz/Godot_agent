"""Release acceptance consumes committed bytes, not a replacement build."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def step(source, name):
    header = '      - name: '+name+'\n'
    assert source.count(header) == 1, 'missing or repeated artifact step'
    return source.split(header, 1)[1].split('\n      - ', 1)[0]


@pytest.mark.parametrize('workflow,name', [
    ('verification.yml', 'Build and verify the installed Windows candidate'),
    ('linux-server.yml', 'Build and install Linux server candidate'),
])
def test_full_or_selected_patch_builds_the_native_candidate(workflow, name):
    source = (ROOT/'.github/workflows'/workflow).read_text('utf-8')
    build = step(source, name)
    assert "if: env.VERIFY_PROFILE == 'full'" in build
    assert "env.VERIFY_PROFILE == 'patch'" in build
    assert "env.PATCH_ARTIFACTS == 'both'" in build
    expected_platform = 'windows' if workflow == 'verification.yml' else 'linux'
    assert f"env.PATCH_ARTIFACTS == '{expected_platform}'" in build
    assert "env.REUSE_RUN_ID == ''" in build
    assert 'build_http_exe.py' in build


@pytest.mark.parametrize('workflow,name,binary', [
    ('verification.yml', 'Verify the committed Windows release binary', 'python/dist/godot_agent_server.exe'),
    ('linux-server.yml', 'Verify and archive the committed Linux release binary', 'python/dist/godot_agent_server'),
])
def test_release_checks_committed_bytes_without_rebuilding(workflow, name, binary):
    source = (ROOT/'.github/workflows'/workflow).read_text('utf-8')
    installed = step(source, name)
    assert "if: env.VERIFY_PROFILE == 'release'" in installed
    assert "env.VERIFY_PROFILE == 'patch'" in installed
    assert 'git diff --exit-code HEAD -- '+binary in installed
    assert 'GODOT_AGENT_TEST_SERVER_EXE=' in installed
    assert 'build_http_exe.py' not in installed
    assert 'Copy-Item' not in installed
    assert 'tar -xzf' not in installed


def test_windows_evidence_contains_the_file_used_by_native_acceptance():
    source = (ROOT/'.github/workflows/verification.yml').read_text('utf-8')
    artifact = source.split('name: windows-verification-evidence\n', 1)[1]
    assert '${{ github.workspace }}/python/dist/godot_agent_server.exe' in artifact
    assert '${{ runner.temp }}/candidate/dist/godot_agent_server.exe' not in artifact


def test_release_linux_archive_is_checked_against_the_installed_file():
    source = (ROOT/'.github/workflows/linux-server.yml').read_text('utf-8')
    installed = step(source, 'Verify and archive the committed Linux release binary')
    archive = step(source, 'Archive exact Linux server artifact')
    assert 'test -x python/dist/godot_agent_server' in installed
    assert 'tar -xOf "$RUNNER_TEMP/godot-agent-linux-x86_64.tar.gz" python/dist/godot_agent_server | cmp - python/dist/godot_agent_server' in archive
    assert 'sha256sum godot-agent-linux-x86_64.tar.gz > SHA256SUMS' in archive


@pytest.mark.parametrize('workflow,old,new,check,args', [
    ('verification.yml', "        if: env.VERIFY_PROFILE == 'full' || (env.VERIFY_PROFILE == 'patch' && (env.PATCH_ARTIFACTS == 'windows' || env.PATCH_ARTIFACTS == 'both') && env.REUSE_RUN_ID == '')\n", "        if: false\n",
     test_full_or_selected_patch_builds_the_native_candidate,
     ('verification.yml', 'Build and verify the installed Windows candidate')),
    ('linux-server.yml', "        if: env.VERIFY_PROFILE == 'release' || (env.VERIFY_PROFILE == 'patch' && ((env.PATCH_ARTIFACTS != 'linux' && env.PATCH_ARTIFACTS != 'both') || env.REUSE_RUN_ID != ''))\n", "        if: false\n",
     test_release_checks_committed_bytes_without_rebuilding,
     ('linux-server.yml', 'Verify and archive the committed Linux release binary', 'python/dist/godot_agent_server')),
    ('verification.yml', 'git diff --exit-code HEAD -- python/dist/godot_agent_server.exe', 'git status --short',
     test_release_checks_committed_bytes_without_rebuilding,
     ('verification.yml', 'Verify the committed Windows release binary', 'python/dist/godot_agent_server.exe')),
    ('verification.yml', 'Verify the committed Windows release binary', 'Removed release artifact check',
     test_release_checks_committed_bytes_without_rebuilding,
     ('verification.yml', 'Verify the committed Windows release binary', 'python/dist/godot_agent_server.exe')),
    ('verification.yml', '${{ github.workspace }}/python/dist/godot_agent_server.exe', '${{ runner.temp }}/candidate/dist/godot_agent_server.exe',
     test_windows_evidence_contains_the_file_used_by_native_acceptance, ()),
    ('linux-server.yml', '| cmp - python/dist/godot_agent_server', '| cat',
     test_release_linux_archive_is_checked_against_the_installed_file, ()),
])
def test_artifact_contract_rejects_removed_guards(tmp_path, monkeypatch, workflow, old, new, check, args):
    folder = tmp_path/'.github/workflows'
    folder.mkdir(parents=True)
    for name in ('verification.yml', 'linux-server.yml'):
        source = (ROOT/'.github/workflows'/name).read_text('utf-8')
        if name == workflow:
            assert old in source
            source = source.replace(old, new, 1)
        (folder/name).write_text(source, 'utf-8')
    monkeypatch.setitem(check.__globals__, 'ROOT', tmp_path)
    with pytest.raises(AssertionError):
        check(*args)
