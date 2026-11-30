"""Bounded ZIP and durable addon-only IO for ADR-0104."""
import configparser
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import uuid
import zipfile


def ordinary(path):
    path = Path(path).absolute()
    for item in (path, *path.parents):
        if item.exists() or item.is_symlink():
            info = item.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError('Symlink/reparse path refused')
    return path


def sha(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def atomic(path, data, mode=0o600):
    ordinary(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.update-tmp')
    ordinary(temp)
    try:
        with open(temp, 'xb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, mode)
        ordinary(path)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    if os.name != 'nt':
        descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


class UpdateStore:
    def __init__(self, addon, job, policy):
        self.addon = ordinary(addon)
        self.job = ordinary(job)
        self.policy = policy  # Runtime supplies the consumer's pure format contract.

    def validate(self):
        ordinary(self.addon)
        ordinary(self.job)
        if not self.addon.is_dir() or self.addon.parent.name != 'addons':
            raise ValueError('Expected deployed addon')
        project = self.addon.parent.parent
        if not (project / 'project.godot').is_file() or self.job.is_relative_to(project):
            raise ValueError('External update state required')
        config = configparser.ConfigParser(interpolation=None)
        config.read(ordinary(self.addon / 'plugin.cfg'), encoding='utf-8')
        if config.get('plugin', 'script').strip('"') != 'editor/native/agent_entry.gd':
            raise ValueError('Not a Godot Agent deployment')
        self.job.mkdir(parents=True, exist_ok=True, mode=0o700)

    def path(self, name, area=None):
        self.policy.relative(name)
        root = self.addon if area is None else self.job / area
        result = ordinary(root / name)
        if not result.is_relative_to(root):
            raise ValueError('Deployment escape')
        return result

    def stage(self, archive, expected, platform):
        if (self.job / 'plan.json').exists() or (self.job / 'stage').exists():
            raise ValueError('Fresh update job required')
        archive = ordinary(archive)
        if archive.stat().st_size > 400_000_000 or sha(archive) != expected:
            raise ValueError('Archive checksum/size mismatch')
        with zipfile.ZipFile(archive) as bundle:
            entries = bundle.infolist()
            if len(entries) > 10001 or len({e.filename for e in entries}) != len(entries):
                raise ValueError('Duplicate/oversized ZIP')
            info = bundle.getinfo('release.json')
            if info.file_size > 2_000_000:
                raise ValueError('Oversized manifest')
            release = self.policy.manifest(json.loads(bundle.read(info), object_pairs_hook=self.policy.unique), platform)
            wanted = {'release.json'} | {self.policy.PREFIX + row['path'] for row in release['files']}
            if {e.filename for e in entries} != wanted:
                raise ValueError('Unmanifested ZIP entry')
            # Preflight every entry before writing even staging files.
            for entry in entries:
                kind = (entry.external_attr >> 16) & 0o170000
                if kind not in (0, stat.S_IFREG) or entry.flag_bits & 1:
                    raise ValueError('ZIP links/encryption refused')
            for row in release['files']:
                entry = bundle.getinfo(self.policy.PREFIX + row['path'])
                if entry.file_size != row['size']:
                    raise ValueError('Manifest size mismatch')
                data = bundle.read(entry)
                if hashlib.sha256(data).hexdigest() != row['sha256']:
                    raise ValueError('Manifest hash mismatch')
                target = self.path(row['path'], 'stage')
                atomic(target, data, row['mode'])
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read(self.path('plugin.cfg', 'stage'), encoding='utf-8')
        if cfg.get('plugin', 'version').strip('"') != release['version'] or cfg.get('plugin', 'script').strip('"') != 'editor/native/agent_entry.gd':
            raise ValueError('Release version/entry mismatch')
        binary = self.path('python/dist/godot_agent_server' + ('.exe' if platform.startswith('windows') else ''), 'stage')
        with binary.open('rb') as stream:
            header = stream.read(20)
        if platform.startswith('windows') and not header.startswith(b'MZ'):
            raise ValueError('Expected Windows executable')
        if platform.startswith('linux') and (header[:5] != b'\x7fELF\x02' or header[18:20] != b'\x3e\x00'):
            raise ValueError('Expected x86-64 ELF')
        return release

    @staticmethod
    def _identity(path):
        if not path.exists():
            return None
        if not path.is_file():
            raise ValueError('Target is not an ordinary file')
        return {'sha256': sha(path), 'size': path.stat().st_size,
                'mode': 0o644 if os.name == 'nt' else stat.S_IMODE(path.stat().st_mode)}

    def identity(self, name):
        return self._identity(self.path(name))

    def staged_identity(self, name):
        return self._identity(self.path(name, 'stage'))

    def backup(self, name):
        source = self.path(name)
        if source.exists():
            target = self.path(name, 'backup')
            atomic(target, source.read_bytes(), stat.S_IMODE(source.stat().st_mode))

    def replace(self, name):
        source = self.path(name, 'stage')
        atomic(self.path(name), source.read_bytes(), stat.S_IMODE(source.stat().st_mode))

    def restore(self, name, before):
        target = self.path(name)
        if before is None:
            target.unlink(missing_ok=True)
            return
        backup = self.path(name, 'backup')
        if self._identity(backup) != before:
            raise ValueError('Backup identity mismatch')
        atomic(target, backup.read_bytes(), before['mode'])

    def save(self, name, value):
        if name not in ('plan.json', 'journal.json', 'result.json'):
            raise ValueError('Unknown state record')
        if name == 'plan.json' and (self.job / name).exists():
            raise ValueError('Immutable plan exists')
        atomic(self.job / name, self.policy.canonical(value))

    def load(self, name):
        path = ordinary(self.job / name)
        if name not in ('plan.json', 'journal.json'):
            raise ValueError('Unknown state record')
        return json.loads(path.read_bytes(), object_pairs_hook=self.policy.unique) if path.exists() else None

    @contextmanager
    def lock(self):
        # One lock per addon, outside the game. Every helper uses this shared path.
        import tempfile
        key = hashlib.sha256(str(self.addon).casefold().encode('utf-8')).hexdigest()
        path = ordinary(Path(tempfile.gettempdir()) / ('godot-agent-update-' + key + '.lock'))
        # Kernel lock releases on crash; never unlink a locked inode/reuse a stale PID.
        with open(path, 'a+b') as stream:
            os.chmod(path, 0o600)
            if os.name == 'nt':
                import msvcrt
                stream.seek(0, 2)
                if not stream.tell():
                    stream.write(b'0')
                    stream.flush()
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                try:
                    yield
                finally:
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                try:
                    yield
                finally:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
