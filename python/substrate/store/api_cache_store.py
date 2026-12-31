"""Read-only API snapshot adapter; never refresh, migrate, mkdir or write.

Explicit snapshots win unless superseded by the installed ClassDB (ADR-0145).
As in the reference, truthy classes are cached and falsy class records retained.
"""
import hashlib
import json
from pathlib import Path

from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES


def _engine_export(classes):
    """Distinguish a stock ClassDB export from an explicit partial dictionary."""
    for owner, method in (('Object', 'call'), ('Node', 'get_node'), ('SceneTree', 'call_group'),
                          ('ClassDB', 'class_get_method_list')):
        record = classes.get(owner)
        if not isinstance(record, dict) or not isinstance(record.get('methods'), dict) or method not in record['methods']:
            return False
    return True


class ApiCacheStore:
    files = None
    def __init__(self, project_root, state_dir=None, addon_dir=None):
        self._project = Path(project_root).absolute()
        self._state = Path(state_dir) if state_dir is not None else None
        self._addon = Path(addon_dir) if addon_dir is not None else None
        self._classes = {}

    @property
    def cache_path(self):
        if self._state is None:
            return self._project / '.agent_history' / 'godot_api_cache.json'
        key = hashlib.sha256(str(self._project).encode('utf-8')).hexdigest()
        return self._state / 'api_cache' / (key + '.json')

    def _bytes(self,path):
        if self.files and path.is_relative_to(self._project):
            return self.files.read_raw(path.relative_to(self._project).as_posix())
        if path.stat().st_size > READ_TEXT_MAX_BYTES: return b''
        with path.open('rb') as handle: return handle.read(READ_TEXT_MAX_BYTES+1)

    def _read(self,path):
        try:
            raw=self._bytes(path)
            if len(raw) > READ_TEXT_MAX_BYTES:
                return {}
            record = json.loads(raw.decode('utf-8'))
        except (OSError, UnicodeError, ValueError):
            return {}
        classes = record.get('classes', {}) if isinstance(record, dict) else {}
        return classes if isinstance(classes, dict) else {}

    def classes(self):
        if self._classes:
            return self._classes
        classes = self._read(self.cache_path)
        legacy = self._project / '.agent_history' / 'godot_api_cache.json'
        if not classes and legacy != self.cache_path:
            classes = self._read(legacy)
        if not classes and self._addon is not None:
            bundled = self._addon / 'agent_api_cache' / 'default_api_cache.json'
            if not bundled.is_file():
                bundled = self._addon / 'default_api_cache.json'
            classes = self._read(bundled)
        self._classes = classes
        return classes

    def _read_snapshot(self,path):
        """Fresh classes and version from one bounded JSON read (ADR-0009)."""
        try:
            raw=self._bytes(path)
            if len(raw) > READ_TEXT_MAX_BYTES:
                return {}, ''
            record = json.loads(raw.decode('utf-8'))
        except AppError as error:
            # Project reads also need the isolated Godot process. Never switch
            # them to direct disk IO; try the independent fallback instead.
            if error.kind != 'unavailable':
                raise
            return {}, ''
        except (OSError, UnicodeError, ValueError):
            return {}, ''
        classes = record.get('classes', {}) if isinstance(record, dict) else {}
        if not isinstance(classes, dict) or not classes:
            return {}, ''
        version = record.get('godot_version', '')
        return classes, version if isinstance(version, str) else ''

    def snapshot(self):
        """Fresh API data/version for existing consumers."""
        classes, version, _source = self.snapshot_with_source()
        return classes, version

    def snapshot_with_source(self):
        """Fresh API data, version, and a path-free provenance label."""
        classes, version = self._read_snapshot(self.cache_path)
        source = 'state_cache' if self._state is not None else 'project_cache'
        legacy = self._project / '.agent_history' / 'godot_api_cache.json'
        if not classes and legacy != self.cache_path:
            classes, version = self._read_snapshot(legacy)
            if classes:
                source = 'project_cache'
        if classes and not _engine_export(classes):
            return classes, version, source
        if self._addon is None:
            return classes, version, source if classes else 'none'
        bundled = self._addon / 'agent_api_cache' / 'default_api_cache.json'
        if not bundled.is_file():
            bundled = self._addon / 'default_api_cache.json'
        export = getattr(self.files, 'classdb', None)
        if export and (classes or bundled.is_file()):
            active = export()
            if isinstance(active, dict):
                builtins, running = active.get('classes'), active.get('godot_version')
                if (isinstance(running, str) and running and running != version and
                        isinstance(builtins, dict) and _engine_export(builtins)):
                    return builtins, running, 'active_classdb'
        if classes:
            return classes, version, source
        classes, version = self._read_snapshot(bundled)
        return classes, version, 'bundled_cache' if classes else 'none'

    def version(self):
        """Read-only convenience; api uses snapshot() to keep fields coherent."""
        return self.snapshot()[1]
