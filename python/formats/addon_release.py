"""Pure addon release format and identities. No filesystem/network/processes."""
import hashlib
import json
import re

PREFIX = 'addons/godot_agent/'
ROOT_UID = 'plugin.gd.uid'
TOP = {'editor', 'python', 'contract', 'agent_api_cache', 'icons', 'docs',
       'plugin.cfg', 'plugin.gd', 'README.md', 'requirements-mcp.txt'}
RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {f'{p}{n}' for p in ('COM', 'LPT') for n in range(1, 10)}
PLATFORMS = ('windows-x86_64', 'linux-x86_64')


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'v?\d+\.\d+\.\d+', value):
        raise ValueError('Expected stable release version')
    return tuple(map(int, value.lstrip('v').split('.')))


def relative(value, *, manual=False):
    if manual and value == ROOT_UID:
        return value
    if not isinstance(value, str) or not value or len(value) > 240:
        raise ValueError('Invalid release path')
    parts = value.split('/')
    if parts[0] not in TOP or any(not p or p in ('.', '..') or p.startswith('.')
            or p.rstrip(' .') != p or any(c in p for c in '\\:\x00<>"|?*')
            or p.split('.')[0].upper() in RESERVED for p in parts):
        raise ValueError('Unsafe release path')
    if any(p in ('__pycache__', 'node_modules') for p in parts):
        raise ValueError('Runtime data is not a release file')
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def manifest(value, platform, *, manual=False):
    if platform not in PLATFORMS or value.get('schema') != 1 or value.get('platform') != platform:
        raise ValueError('Release platform/schema mismatch')
    version(value.get('version'))
    rows = value.get('files')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 10000:
        raise ValueError('Invalid file manifest')
    names, total = set(), 0
    for row in rows:
        name = relative(row['path'], manual=manual)
        if name.casefold() in names:
            raise ValueError('Duplicate/case-colliding path')
        names.add(name.casefold())
        if not re.fullmatch('[0-9a-f]{64}', row['sha256']) or type(row['size']) is not int:
            raise ValueError('Invalid file identity')
        if not 0 <= row['size'] <= 160_000_000 or row['mode'] not in (0o644, 0o755):
            raise ValueError('Invalid size/mode')
        total += row['size']
    required = {'plugin.cfg', 'plugin.gd', 'editor/native/agent_entry.gd',
                'python/channels/mcp/stdio.py', 'requirements-mcp.txt',
                'python/dist/godot_agent_server' + ('.exe' if platform.startswith('windows') else '')}
    if manual:
        required.add(ROOT_UID)
    if total > 800_000_000 or not required <= names:
        raise ValueError('Incomplete/oversized release')
    return value


def asset(release, platform):
    tag = release['tag_name']
    version(tag)
    if release.get('draft') or release.get('prerelease') or platform not in PLATFORMS:
        raise ValueError('Not a stable platform release')
    name = f'godot-agent-{tag}-{platform}.zip'
    matches = [a for a in release.get('assets', []) if a.get('name') == name]
    if len(matches) != 1:
        raise ValueError('Complete platform asset not found')
    item = matches[0]
    expected = f'https://github.com/zzzlichzzz/Godot_agent/releases/download/{tag}/{name}'
    if item.get('browser_download_url') != expected or not re.fullmatch('sha256:[0-9a-f]{64}', item.get('digest', '')):
        raise ValueError('Unverified release asset')
    return {'version': tag.lstrip('v'), 'download_url': expected, 'sha256': item['digest'][7:],
            'html_url': f'https://github.com/zzzlichzzz/Godot_agent/releases/tag/{tag}',
            'body': str(release.get('body', ''))[:100000], 'tag': tag}
