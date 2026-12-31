"""Bounded, on-demand exchange with a local editor; no sockets or cached snapshots."""
import hashlib
import json
import os
import stat
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory

from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy
from python.substrate.editor.dotnet_issues import issues
from python.substrate.engine.structural_overlay import plain
from python.substrate.fs.godot_io import GodotFiles

_WAIT_SECONDS = 1.5
_REPLY_BYTES = 128 * 1024
_METADATA_FILE = '.godot/editor/project_metadata.cfg'
_METADATA_BYTES = 256 * 1024
_SECTIONS = frozenset(('editor', 'runtime', 'editor_metadata', 'diagnostics'))


def _unavailable(reason):
    return AppError('unavailable', 'Локальный контекст редактора недоступен.', details={'reason': reason})


class LocalEditorContext:
    def __init__(self, project, state, *, path_policy=None):
        self.project = Path(os.path.abspath(project))
        self._policy = path_policy or PathPolicy(self.project)
        self.state = Path(state)
        self._metadata = GodotFiles(str(self.project), max_bytes=_METADATA_BYTES)
        self._direct = ContextVar('local_editor_direct_request', default=None)
        self._diagnostic_provenance_key = os.urandom(32)

    @contextmanager
    def direct_request(self, sections=None):
        # An indirect tool call must not inherit diagnostics permission from
        # an unrelated direct context request on the same thread.
        token = self._direct.set(sections == ['diagnostics'])
        try:
            yield
        finally:
            self._direct.reset(token)

    def _require_direct(self, section=None):
        diagnostics = self._direct.get()
        if diagnostics is None or (section == 'diagnostics' and not diagnostics):
            raise _unavailable('no_module')

    def _mailbox(self):
        if not self.state.is_absolute() or self.state.as_posix().startswith('//'):
            raise _unavailable('editor_state_unavailable')
        state = Path(os.path.abspath(self.state))
        plain(state)
        plain(self.project)
        if not state.is_dir() or state.is_relative_to(self.project) or self.project.is_relative_to(state):
            raise _unavailable('editor_state_unavailable')
        root = self.project.as_posix().rstrip('/')
        key = hashlib.sha256((root.lower() if os.name == 'nt' else root).encode('utf-8')).hexdigest()[:32]
        mailbox = state / ('mcp-' + key)
        mailbox.mkdir(mode=0o700, exist_ok=True)
        plain(mailbox)
        info = mailbox.stat()
        if os.name != 'nt' and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise _unavailable('editor_state_unavailable')
        return mailbox

    def snapshot(self, section):
        self._require_direct(section)
        if section not in _SECTIONS:
            raise ValueError('Unknown editor context section')
        if section == 'diagnostics' and os.environ.get('GODOT_AGENT_MCP_DIAGNOSTICS') != '1':
            raise _unavailable('diagnostics_disabled')
        try:
            mailbox = self._mailbox()
            with TemporaryDirectory(prefix='req-', dir=mailbox, ignore_cleanup_errors=True) as directory:
                data = self._exchange(Path(directory), section)
                if section == 'diagnostics':
                    data.pop('build', None)
                    metadata = data.pop('dotnet', None)
                    if data.get('status') == 'ok' and isinstance(metadata, dict) and metadata.get('assembly'):
                        data['build'] = issues(self.project, metadata, self._policy,
                                               self._diagnostic_provenance_key)
                return data
        except (OSError, AppError) as exc:
            if isinstance(exc, AppError) and exc.kind == 'unavailable':
                raise
            raise _unavailable('editor_state_unavailable') from None

    def _exchange(self, directory, section):
        deadline = time.monotonic() + _WAIT_SECONDS
        temp = directory / 'request.tmp'
        temp.write_text(json.dumps({'section': section, 'expires': time.time() + _WAIT_SECONDS}), encoding='utf-8')
        temp.replace(directory / 'request.json')
        reply = directory / 'reply.json'
        while time.monotonic() < deadline:
            try:
                plain(reply)
                if not stat.S_ISREG(reply.lstat().st_mode):
                    break
                with reply.open('rb') as handle:
                    raw = handle.read(_REPLY_BYTES + 1)
                if len(raw) <= _REPLY_BYTES:
                    data = json.loads(raw)
                    if isinstance(data, dict):
                        return data
                break
            except FileNotFoundError:
                time.sleep(0.04)
            except ValueError:
                break
        raise _unavailable('no_bridge')

    def metadata(self):
        self._require_direct()
        return self._metadata.read_raw(_METADATA_FILE)
