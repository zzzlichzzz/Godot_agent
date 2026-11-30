"""Deterministic complete platform package. Never publishes or downloads binaries."""
import argparse
import configparser
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from python.formats import addon_release as release


def build(platform, output):
    if platform not in release.PLATFORMS:
        raise ValueError('Unsupported platform')
    output = Path(output).resolve()
    if output.is_relative_to(ROOT):
        raise ValueError('Build outside the repository')
    output.mkdir(parents=True, exist_ok=True)
    config = configparser.ConfigParser(interpolation=None)
    config.read(ROOT / 'plugin.cfg', encoding='utf-8')
    version = config.get('plugin', 'version').strip('"')
    release.version(version)
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode('utf-8').split('\0')
    # Untracked code cannot accidentally become a release. Commit before final packaging.
    files = []
    for name in tracked:
        if not name or name.split('/')[0] not in release.TOP:
            continue
        if name.endswith(('.pyc', '.uid')) or '/__pycache__/' in name or '/tests/' in name:
            continue
        if name.startswith('python/dist/'):
            wanted = 'python/dist/godot_agent_server' + ('.exe' if platform.startswith('windows') else '')
            if name != wanted:
                continue
        release.relative(name)
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            raise ValueError('Only regular tracked files may ship')
        data = path.read_bytes()
        mode = 0o755 if name == 'python/dist/godot_agent_server' else 0o644
        files.append((name, data, mode))
    manifest = {'schema': 1, 'version': version, 'platform': platform,
                'files': [{'path': n, 'size': len(b), 'sha256': hashlib.sha256(b).hexdigest(), 'mode': m}
                          for n, b, m in files]}
    release.manifest(manifest, platform)
    target = output / f'godot-agent-v{version}-{platform}.zip'
    if target.exists():
        raise ValueError('Refusing to overwrite a prepared release')
    with zipfile.ZipFile(target, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, data, mode in [('release.json', release.canonical(manifest), 0o644)] + files:
            entry = zipfile.ZipInfo(name if name == 'release.json' else release.PREFIX + name, (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (0o100000 | mode) << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, data)
    checksum = hashlib.file_digest(target.open('rb'), 'sha256').hexdigest()
    (output / (target.name + '.sha256')).write_text(checksum + '  ' + target.name + '\n', encoding='ascii')
    print(json.dumps({'file': str(target), 'sha256': checksum, 'files': len(files), 'platform': platform}))
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--platform', required=True, choices=release.PLATFORMS)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    build(args.platform, args.output)
