"""Deterministic complete platform package. Never publishes or downloads binaries."""
import argparse
import configparser
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from python.formats import addon_release as release


def _package_names(platform, *, manual=False):
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode('utf-8').split('\0')
    wanted = 'python/dist/godot_agent_server' + ('.exe' if platform.startswith('windows') else '')
    names = [n for n in tracked if (n.split('/')[0] in release.TOP or (manual and n == release.ROOT_UID))
             and not n.endswith('.pyc') and '/__pycache__/' not in n and '/tests/' not in n
             and (not n.startswith('python/dist/') or n == wanted)]
    included = set(names)
    for name in names:
        # Older updaters do not accept plugin.gd.uid at the archive root of the addon.
        if name.endswith(('.gd', '.gdshader')) and (manual or name != 'plugin.gd') and name + '.uid' not in included:
            raise ValueError(f'Commit UID sidecar for {name} before packaging')
        if name.endswith('.uid') and (name[:-4] not in included or name.endswith('.uid.uid')):
            continue
        yield name


def _zip_timestamp(manifest):
    # Godot can reuse loaded scripts when an extractor restores the old mtime.
    # Include the whole manifest so a UID-only change refreshes its resource too.
    # Use a fixed range after the legacy 2026-01-01 stamp, in two-second ZIP ticks.
    start = datetime(2026, 1, 2)
    tick = timedelta(seconds=2)
    slots = (datetime(2026, 12, 1) - start) // tick
    return (start + tick * (int(release.digest(manifest), 16) % slots)).timetuple()[:6]


def build(platform, output, *, manual=False):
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
    # Untracked code cannot accidentally become a release. Commit before final packaging.
    files = []
    for name in _package_names(platform, manual=manual):
        release.relative(name, manual=manual)
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            raise ValueError('Only regular tracked files may ship')
        data = path.read_bytes()
        mode = 0o755 if name == 'python/dist/godot_agent_server' else 0o644
        files.append((name, data, mode))
    manifest = {'schema': 1, 'version': version, 'platform': platform,
                'files': [{'path': n, 'size': len(b), 'sha256': hashlib.sha256(b).hexdigest(), 'mode': m}
                          for n, b, m in files]}
    release.manifest(manifest, platform, manual=manual)
    suffix = '-manual' if manual else ''
    target = output / f'godot-agent-v{version}-{platform}{suffix}.zip'
    if target.exists():
        raise ValueError('Refusing to overwrite a prepared release')
    timestamp = _zip_timestamp(manifest)
    with zipfile.ZipFile(target, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, data, mode in [('release.json', release.canonical(manifest), 0o644)] + files:
            entry = zipfile.ZipInfo(name if name == 'release.json' else release.PREFIX + name, timestamp)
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
    parser.add_argument('--manual', action='store_true', help='Manual installation with root UID, not for auto-update')
    args = parser.parse_args()
    build(args.platform, args.output, manual=args.manual)
