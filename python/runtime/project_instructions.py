"""Private editor mode of the installed server. No HTTP, model, or project-supplied argv."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

from python.formats.mcp_instructions import PRIORITY as PRIORITY
from python.kernel import wal_log
from python.kernel.approval import require_explicit_confirmation
from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.paths import PathPolicy
from python.runtime.context import ModuleContext
from python.substrate.panel_state import ExternalPanelState
from python.substrate.store.backups import FileBackups
from python.substrate.store.journal import FileJournal
from python.substrate.store.lock import FileLock


class _RequestLock(FileLock):
    """One synchronous request: retain the project lock across nested funnel calls."""
    depth = 0

    def acquire(self):
        if not self.depth and not super().acquire():
            return False
        self.depth += 1
        return True

    def release(self):
        self.depth -= 1
        if not self.depth:
            super().release()


class _Journal(FileJournal):
    def __init__(self, folder, guard):
        super().__init__(guard.check(folder, directory=True))
        self.guard = guard

    def path(self, plan_id):
        if not re.fullmatch('plan_[0-9a-f]{12}', plan_id):
            raise AppError('invalid_input', 'Неверный план.')
        return str(self.guard.check(super().path(plan_id)))


class _Backups(FileBackups):
    def __init__(self, folder, guard):
        super().__init__(guard.check(folder, directory=True))
        self.guard = guard

    def _path(self, token):
        return str(self.guard.check(super()._path(token)))


def _input(project, files):
    try:
        info = (project / 'AGENTS.md').lstat()
    except FileNotFoundError:
        return None, os.path.lexists(project / 'CLAUDE.md')
    if (not stat.S_ISREG(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400
            or info.st_nlink != 1 or info.st_size > READ_TEXT_MAX_BYTES):
        raise AppError('denied', 'Нужен обычный файл AGENTS.md без ссылок.')
    return files.read_raw('AGENTS.md'), False


def run(project, addon, state, command, plan_id='', digest='', approved=False, *, profile='cli'):
    from python.modules.assistant.write import app as assistant
    from python.modules.assistant.write.operations import instructions
    from python.modules.editing.rollback import app as rollback, recover
    from python.modules.editing.write_apply import app as apply
    from python.substrate.fs.atomic_write import AtomicFileWriter
    from python.substrate.fs.disk_fs import DiskFileSystem
    from python.substrate.fs.godot_io import GodotFiles
    from python.substrate.fs.godot_writer import GodotWriter

    guard = ExternalPanelState(state, project)
    guard.check(state, directory=True)
    shared = guard.check(state / 'rebuild_state' / 'cli', directory=True)
    key = hashlib.sha256(project.as_posix().encode('utf-8')).hexdigest()
    folder = shared / 'instructions' / key
    marker = guard.check(folder / 'seen')
    if command == 'offer' and marker.exists():
        return {'state': 'SEEN'}
    journal = _Journal(folder / 'journal', guard)
    files = (DiskFileSystem if profile == 'test' else GodotFiles)(project)
    lock = _RequestLock(shared)
    ports = dict(lock=lock, journal=journal, backups=_Backups(folder / 'backup', guard),
                 writer=(AtomicFileWriter if profile == 'test' else GodotWriter)(project),
                 instruction_input=lambda: _input(project, files))
    ctx = ModuleContext(profile, ports=ports, path_policy=PathPolicy(project, agent_dir=addon))

    def dispatch(tool, args):
        app = {'write_apply': apply, 'write_rollback': rollback,
               'assistant_confirm': assistant, 'assistant_rollback': assistant}[tool]
        return app.call(tool, args, ctx)

    ctx.bind_caller(dispatch)
    if not lock.acquire():
        raise AppError('conflict', 'Проект занят.')
    try:
        for pending in journal.plan_ids():
            entries = journal.read(pending)
            if wal_log.state_of(entries) in ('APPLYING', 'ROLLING_BACK'):
                instructions.owned(ctx, pending, entries)
                require_explicit_confirmation(entries, ctx.path_policy)
                _input(project, files)
        if any(item['action'] in ('failed', 'lock_busy') for item in recover(ports)):
            raise AppError('conflict', 'Не завершено восстановление AGENTS.md.')
        result = instructions.execute(ctx, 'preview' if command == 'offer' else command, plan_id, digest, approved)
        if result['state'] in ('INSTALLED', 'CUSTOM', 'REJECTED', 'ROLLED_BACK', 'COMMITTED'):
            guard.write_text(marker, '1\n')
        return result
    finally:
        lock.release()


def main(argv):
    from python.runtime.exe_binding import bind_cli_editor, bound_project
    from python.runtime.installation import runtime_lease
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('command', choices=('offer', 'preview', 'apply', 'decline', 'rollback'))
    parser.add_argument('--state', required=True, type=Path)
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--godot-bin', required=True)
    parser.add_argument('--request', required=True)
    parser.add_argument('--plan-id', default='')
    parser.add_argument('--digest', default='')
    parser.add_argument('--approved', action='store_true')
    args = parser.parse_args(argv)
    project = bound_project(sys.executable)
    state = args.state
    if (args.project != project or not args.godot_bin or not state.is_absolute() or '..' in state.parts
            or state.drive.startswith('\\\\') or not re.fullmatch('[0-9a-f]{32}', args.request)):
        raise AppError('denied', 'Неверная установка или запрос.')
    guard = ExternalPanelState(state, project)
    output = guard.check(state / ('godot_agent_instructions_' + args.request + '.json'))
    if output.exists():
        raise AppError('conflict', 'Запрос уже обработан.')
    try:
        bind_cli_editor(args.godot_bin, project, os.environ)
        with runtime_lease():
            value = run(project, Path(sys.executable).parents[2], state, args.command,
                        args.plan_id, args.digest, args.approved)
    except AppError as exc:
        value = dict(state='ERROR', kind=exc.kind)
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        value = dict(state='ERROR', kind='unavailable')
    guard.write_text(output, json.dumps(dict(value, request=args.request), ensure_ascii=False) + '\n')
    return 2 if value['state'] == 'ERROR' else 0
