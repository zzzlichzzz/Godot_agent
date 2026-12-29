"""ADR-0116: rebuild only full/fresh affected patch; release consumes committed bytes."""
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[3]
NATIVE = {
    'verification.yml': ('windows', 'Build and verify the installed Windows candidate',
        'Verify the committed Windows release binary', 'python/dist/godot_agent_server.exe'),
    'linux-server.yml': ('linux', 'Build and install Linux server candidate',
        'Verify and archive the committed Linux release binary', 'python/dist/godot_agent_server'),
}


def build_condition(platform):
    return ("env.VERIFY_PROFILE == 'full' || (env.VERIFY_PROFILE == 'patch' && "
        f"(env.PATCH_ARTIFACTS == '{platform}' || env.PATCH_ARTIFACTS == 'both') "
        "&& env.REUSE_RUN_ID == '')")


def committed_condition(platform):
    return ("env.VERIFY_PROFILE == 'release' || (env.VERIFY_PROFILE == 'patch' && "
        f"((env.PATCH_ARTIFACTS != '{platform}' && env.PATCH_ARTIFACTS != 'both') "
        "|| env.REUSE_RUN_ID != ''))")


def condition(block):
    values = [line.strip()[4:] for line in block.splitlines() if line.strip().startswith('if: ')]
    assert len(values) == 1, 'missing or repeated artifact condition'
    return values[0]


def step(source, name):
    header = '      - name: '+name+'\n'
    assert source.count(header) == 1, 'missing or repeated artifact step'
    return source.split(header, 1)[1].split('\n      - ', 1)[0]


@pytest.mark.parametrize('workflow', NATIVE)
def test_only_full_or_fresh_affected_patch_rebuilds_the_native_candidate(workflow):
    platform, name, _, _ = NATIVE[workflow]
    source = (ROOT/'.github/workflows'/workflow).read_text('utf-8')
    build = step(source, name)
    assert condition(build) == build_condition(platform)
    assert 'build_http_exe.py' in build
    assert '--candidate' in build
    if platform == 'windows':
        assert 'Copy-Item -LiteralPath $candidate -Destination $installed' in build
        assert '(Get-FileHash $candidate).Hash -ne (Get-FileHash $installed).Hash' in build
        assert 'GODOT_AGENT_TEST_SERVER_EXE=$installed' in build
    else:
        assert 'install -Dm755 "$RUNNER_TEMP/candidate/dist/godot_agent_server" python/dist/godot_agent_server' in build
        assert 'test -x python/dist/godot_agent_server' in build
        assert 'GODOT_AGENT_TEST_SERVER_EXE=$PWD/python/dist/godot_agent_server' in build


@pytest.mark.parametrize('workflow', NATIVE)
def test_release_and_reused_or_unaffected_patch_check_committed_bytes_without_rebuilding(workflow):
    platform, _, name, binary = NATIVE[workflow]
    source = (ROOT/'.github/workflows'/workflow).read_text('utf-8')
    installed = step(source, name)
    assert condition(installed) == committed_condition(platform)
    assert 'git diff --exit-code HEAD -- '+binary in installed
    assert 'GODOT_AGENT_TEST_SERVER_EXE=' in installed
    assert 'build_http_exe.py' not in installed
    assert 'Copy-Item' not in installed
    assert 'tar -xzf' not in installed


def upload(source, name):
    uploads = [re.split(r'\n(?:  \S|      - )', block, maxsplit=1)[0] for block in
        source.split('      - uses: actions/upload-artifact@')[1:]]
    matches = [block for block in uploads if '\n          name: '+name+'\n' in block]
    assert len(matches) == 1, 'missing or repeated named upload'
    assert '\n          archive: true\n' in matches[0]
    return matches[0]


def test_windows_candidate_is_exactly_the_file_used_by_native_acceptance():
    source = (ROOT/'.github/workflows/verification.yml').read_text('utf-8')
    artifact = upload(source, 'windows-server-candidate')
    assert condition(artifact) == build_condition('windows')
    assert '\n          path: ${{ github.workspace }}/python/dist/godot_agent_server.exe\n' in artifact
    assert '${{ runner.temp }}/candidate/dist/godot_agent_server.exe' not in artifact
    evidence = upload(source, 'windows-verification-evidence')
    assert condition(evidence) == 'always()'
    assert '\n          path: ${{ runner.temp }}/windows-verification.json\n' in evidence


def test_release_linux_archive_is_checked_against_the_installed_file():
    source = (ROOT/'.github/workflows/linux-server.yml').read_text('utf-8')
    installed = step(source, 'Verify and archive the committed Linux release binary')
    assert 'test -x python/dist/godot_agent_server' in installed
    archived = step(source, 'Archive exact Linux server artifact')
    assert condition(archived) == ("env.VERIFY_PROFILE == 'full' || env.VERIFY_PROFILE == 'release' || "
        "(env.VERIFY_PROFILE == 'patch' && (env.PATCH_ARTIFACTS == 'linux' || env.PATCH_ARTIFACTS == 'both'))")
    assert 'install -Dm755 python/dist/godot_agent_server "$RUNNER_TEMP/stage/python/dist/godot_agent_server"' in archived
    assert 'tar -C "$RUNNER_TEMP/stage" -czf "$RUNNER_TEMP/godot-agent-linux-x86_64.tar.gz" python/dist/godot_agent_server' in archived
    assert 'tar -xOf "$RUNNER_TEMP/godot-agent-linux-x86_64.tar.gz" python/dist/godot_agent_server | cmp - python/dist/godot_agent_server' in archived
    assert 'sha256sum godot-agent-linux-x86_64.tar.gz > SHA256SUMS' in archived


def test_linux_dotnet_rename_is_explicit_and_checks_the_installed_binary():
    caller = (ROOT/'.github/workflows/verification.yml').read_text('utf-8')
    source = (ROOT/'.github/workflows/linux-server.yml').read_text('utf-8')
    for workflow in (caller, source):
        assert re.search(r'      linux_dotnet_rename:\n(?:        description: .*\n)?'
                         r'        type: boolean\n        default: false\n', workflow)
    assert '      linux_dotnet_rename: ${{ inputs.linux_dotnet_rename || false }}' in caller
    block = step(source, 'Run Godot .NET rename on the installed Linux server')
    assert condition(block) == 'inputs.linux_dotnet_rename'
    assert source.index(block) > source.index('Run risk-scoped patch acceptance on Linux')
    assert 'build_http_exe' not in block and 'GITHUB_ENV' not in block
    assert 'test "$GODOT_AGENT_TEST_SERVER_EXE" = "$PWD/python/dist/godot_agent_server"' in block
    assert 'mono.zip\' | sha256sum -c' in block.partition('unzip -q')[0] and 'unzip -q mono.zip' in block
    assert 'sdk.tar.gz\' | sha512sum -c' in block.partition('tar -xzf')[0] and 'tar -xzf sdk.tar.gz' in block
    assert 'tests/py/live/dotnet_script_rename.py' in block
    assert 'tests/py/live/dotnet_installed_rename.py' in block
    assert '--junitxml="$RUNNER_TEMP/dotnet.xml"' in block
    assert 'tools/check_native_junit.py dotnet "$RUNNER_TEMP/dotnet.xml"' in block
    assert '${{ runner.temp }}/dotnet.xml' in upload(source, 'linux-verification-evidence')


@pytest.mark.parametrize('workflow,old,new,check,args', [
    *[(workflow, '        if: '+build_condition(platform)+'\n', '',
       test_only_full_or_fresh_affected_patch_rebuilds_the_native_candidate, (workflow,))
      for workflow, (platform, _, _, _) in NATIVE.items()],
    *[(workflow, " && env.REUSE_RUN_ID == ''", '',
       test_only_full_or_fresh_affected_patch_rebuilds_the_native_candidate, (workflow,))
      for workflow in NATIVE],
    *[(workflow, f"(env.PATCH_ARTIFACTS == '{platform}' || env.PATCH_ARTIFACTS == 'both')", 'true',
       test_only_full_or_fresh_affected_patch_rebuilds_the_native_candidate, (workflow,))
      for workflow, (platform, _, _, _) in NATIVE.items()],
    *[(workflow, '        if: '+committed_condition(platform)+'\n', '',
       test_release_and_reused_or_unaffected_patch_check_committed_bytes_without_rebuilding, (workflow,))
      for workflow, (platform, _, _, _) in NATIVE.items()],
    ('verification.yml', 'git diff --exit-code HEAD -- python/dist/godot_agent_server.exe', 'git status --short',
     test_release_and_reused_or_unaffected_patch_check_committed_bytes_without_rebuilding, ('verification.yml',)),
    ('verification.yml', 'Verify the committed Windows release binary', 'Removed release artifact check',
     test_release_and_reused_or_unaffected_patch_check_committed_bytes_without_rebuilding, ('verification.yml',)),
    ('verification.yml', '${{ github.workspace }}/python/dist/godot_agent_server.exe', '${{ runner.temp }}/candidate/dist/godot_agent_server.exe',
     test_windows_candidate_is_exactly_the_file_used_by_native_acceptance, ()),
    ('verification.yml', '(Get-FileHash $candidate).Hash -ne (Get-FileHash $installed).Hash', '$false',
     test_only_full_or_fresh_affected_patch_rebuilds_the_native_candidate, ('verification.yml',)),
    ('linux-server.yml', 'install -Dm755 "$RUNNER_TEMP/candidate/dist/godot_agent_server"', 'cp candidate',
     test_only_full_or_fresh_affected_patch_rebuilds_the_native_candidate, ('linux-server.yml',)),
    ('linux-server.yml', '| cmp - python/dist/godot_agent_server', '| cat',
     test_release_linux_archive_is_checked_against_the_installed_file, ()),
    ('linux-server.yml', 'sha256sum godot-agent-linux-x86_64.tar.gz > SHA256SUMS', 'true',
     test_release_linux_archive_is_checked_against_the_installed_file, ()),
    *[('linux-server.yml', old, 'true', test_linux_dotnet_rename_is_explicit_and_checks_the_installed_binary, ())
      for old in ('if: inputs.linux_dotnet_rename', 'sha512sum -c', 'tools/check_native_junit.py dotnet',
                  'tests/py/live/dotnet_installed_rename.py')],
])
def test_artifact_contract_rejects_removed_guards(tmp_path, monkeypatch, workflow, old, new, check, args):
    check(*args)  # Prove the unmodified contract passes; do not accept a vacuous mutation failure.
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
