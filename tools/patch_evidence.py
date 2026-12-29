"""Verify a two-platform patch against an independently reviewed selection and totals."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import check_native_junit, verify

SERVERS = {'linux': 'python/dist/godot_agent_server', 'windows': 'python/dist/godot_agent_server.exe'}


def require(test, reason):
    if not test:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*arguments):
    return subprocess.check_output(['git', *arguments], cwd=ROOT)


def candidate(folder, platform):
    if platform == 'windows':
        data = (folder/'windows-server-candidate/godot_agent_server.exe').read_bytes()
        require(data.startswith(b'MZ'), 'invalid Windows candidate')
        return data
    package = folder/'linux-x86_64-server'
    archive = package/'godot-agent-linux-x86_64.tar.gz'
    require((package/'SHA256SUMS').read_text('ascii').split() == [sha(archive.read_bytes()), archive.name],
            'Linux archive checksum mismatch')
    with tarfile.open(archive, 'r:gz') as tar:
        member = tar.next()
        require(member and member.name == SERVERS['linux'] and member.isfile() and member.mode == 0o755
                and 0 < member.size <= 120_000_000, 'invalid Linux archive member')
        data = tar.extractfile(member).read()
        require(data.startswith(b'\x7fELF') and tar.next() is None, 'invalid Linux payload')
        return data


def validate(raw, platform, source, behavior, selection, count, digest, previous=None):
    report = json.loads(raw)
    native = 'win32' if platform == 'windows' else 'linux'
    require(report['platform'] == native and report['profile'] == 'patch' and report['phase'] == 'all'
            and report['status'] == 'ok' and report['patch_complete'] is True, 'incomplete native patch')
    require(report['source'] == source and report['patch_behavior_sha256'] == behavior
            and report['selection'] == selection, 'source, behavior or selection mismatch')
    environment = report['environment']
    require(environment['platform'] == native and digest == report['native_server_sha256']
            == environment['tools']['GODOT_AGENT_TEST_SERVER_EXE']['file_sha256'], 'server SHA256 mismatch')
    checks = report['checks']
    names = verify.patch_check_names(SimpleNamespace(module=selection['modules'], test=selection['tests']))
    static = [name for name, _ in verify.selfcheck.STATIC_CHECKS]
    require([c['name'] for c in checks] == static + names and all(c['status'] == 'ok' for c in checks),
            'missing, repeated or unsuccessful checks')
    if previous is None:
        require(report['reused'] is None, 'unexpected reuse')
        require(type(count) is int and count > 0 and checks[-1]['detail'] == f'{count} случаев, без ошибок и пропусков',
                'wrong selected test count')
    else:
        original = json.loads(previous)
        reused = report['reused']
        commit = original['source']['commit']
        require(reused and reused['source_commit'] == commit and reused['sha256'] == sha(previous)
                and reused['checks'] == names and environment == original['environment'], 'invalid reuse evidence')
        for item, old in zip(checks[len(static):], original['checks'][len(static):], strict=True):
            require(item['detail'] == f"reused from {commit} ({old['detail']})" and item['seconds'] == 0,
                    'reused result differs from original')


def installed(platform, data, committed):
    rel = SERVERS[platform]
    path = ROOT / rel
    require(not path.is_symlink() and path.read_bytes() == data, 'installed server differs: ' + platform)
    if committed:
        mode = b'100755' if platform == 'linux' else b'100644'
        require(git('ls-tree', 'HEAD', '--', rel).split()[0] == mode and git('show', 'HEAD:' + rel) == data,
                'Git server mode or bytes differ: ' + platform)


def check(folder, selection, counts, *, previous=None, check_installed=False, dotnet=False):
    require(selection['artifacts'] == sorted(SERVERS) and selection['modules'] and selection['tests'],
            'expected a reviewed patch selection for both platforms')
    verify.validate(SimpleNamespace(profile='patch', module=selection['modules'], test=selection['tests'],
                                    phase='all', artifact=selection['artifacts']))
    source = verify.source_identity()
    behavior = verify.patch_behavior_identity(selection['tests'])
    original = previous or folder
    reference = source
    if previous:
        # Reuse here is deliberately limited to the commit installing just these two servers.
        require(set(git('diff', '--name-only', 'HEAD^', 'HEAD').decode().splitlines()) == set(SERVERS.values()),
                'expected a server-only commit')
        reference = dict(source, commit=git('rev-parse', 'HEAD^').decode().strip())
    result = {}
    for platform in SERVERS:
        name = f'{platform}-verification-evidence/{platform}-verification.json'
        data = candidate(original, platform)
        digest = sha(data)
        raw = (original/name).read_bytes()
        validate(raw, platform, reference, behavior, selection, counts[platform], digest)
        if previous:
            validate((folder/name).read_bytes(), platform, source, behavior, selection, counts[platform], digest, raw)
            if platform == 'linux':
                require(candidate(folder, platform) == data, 'repackaged Linux payload differs')
        if check_installed or previous:
            installed(platform, data, bool(previous))
        result[platform] = dict(sha256=digest, selected=counts[platform])
    if dotnet:
        evidence = original/'linux-verification-evidence'
        require((evidence/'dotnet-server.sha256').read_text('utf-8').split()[0] == result['linux']['sha256'],
                'wrong Linux .NET server')
        result['dotnet_linux'] = check_native_junit.validate(evidence/'dotnet.xml', 'dotnet')
    return dict(source=source, behavior=behavior, servers=result, reused=bool(previous),
                installed=check_installed or bool(previous))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='verified Actions artifacts in named subdirectories')
    parser.add_argument('--selection', type=Path, required=True, help='reviewed JSON: modules, tests, artifacts')
    for platform in SERVERS:
        parser.add_argument('--' + platform, type=int, required=True, help='independently collected test count')
    parser.add_argument('--previous', type=Path, help='original artifacts for a server-only reuse commit')
    parser.add_argument('--installed', action='store_true')
    parser.add_argument('--dotnet', action='store_true', help='require the additional Linux .NET suite')
    args = parser.parse_args()
    try:
        result = check(args.directory, json.loads(args.selection.read_bytes()),
                       {platform: getattr(args, platform) for platform in SERVERS}, previous=args.previous,
                       check_installed=args.installed, dotnet=args.dotnet)
    except (ValueError, KeyError, TypeError, IndexError, OSError, tarfile.TarError, subprocess.SubprocessError) as err:
        parser.error(str(err))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
