"""Lazy corrected-native read adapter; all index/log state stays in the profile.

No native initializer, migration, function-card dependency or network activation.
The shared lock protects legacy data/history overrides and cache-migration suppression.
"""
import hashlib
from contextlib import nullcontext
from functools import partial
from itertools import chain
import os
from pathlib import Path
from threading import RLock

from python.kernel.errors import AppError
from python.kernel.paths import normalize_rel

_LOCK = RLock()


def _contains(root, path):
    try:
        return os.path.commonpath((root, path)) == root
    except ValueError:
        return False


def _scripts(root, rows, librarian, index, policy):
    """Read only current, permitted index members in the private Godot snapshot."""
    for row in rows[:index.MAX_FILES]:
        rel = row.get('path') if isinstance(row, dict) else None
        if not isinstance(rel, str) or not rel.lower().endswith('.gd') or normalize_rel(rel) != rel:
            continue
        if any(part.startswith('.') or part in index.SKIP_DIRS for part in rel.split('/')):
            continue
        if not librarian.can_read_project_path(rel, root, **policy):
            continue
        try:
            text, cut = librarian.read_project_file(root, 'res://' + rel, max_chars=200000)
        except OSError:
            yield rel, None
        else:
            yield rel, None if cut else text


def _named(query, rows):
    """A single word can be an exact symbol or a filename in this project."""
    word = query.strip().casefold()
    if not word.isidentifier():
        return False
    return any(Path(row['path']).stem.casefold() == word or
               any(s.split(':', 1)[-1].casefold() == word for s in row.get('symbols', ()))
               for row in rows)


class LibrarianRead:
    project_view = None
    supports_csharp = True

    def view(self, **options):
        return self.project_view(self._project,self.addon_dir,**options) if self.project_view else nullcontext(self._project)

    def __init__(self, project_root, state_dir, addon_dir):
        self._project = os.path.abspath(os.fspath(project_root))
        self._state = Path(state_dir).absolute()
        self.addon_dir = str(Path(addon_dir).absolute())
        key = hashlib.sha256(self._project.encode("utf-8")).hexdigest()
        self.storage_base = self._state / "context_ask" / key
        self.log_path = self.storage_base / "minilich_brain" / "librarian_log.jsonl"
        self.history_dir = self.storage_base / "agent_history"
        self._index_state = {}

    def _guard_storage(self):
        profile = os.path.normcase(os.path.realpath(self._state))
        project = os.path.normcase(os.path.realpath(self._project))
        paths = (self.storage_base, self.log_path.parent, self.log_path, self.history_dir,
                 self.history_dir / "snapshots", self.history_dir / "journal.json",
                 self.history_dir / "godot_api_cache.json")
        for path in paths:
            actual = os.path.normcase(os.path.realpath(path))
            if _contains(project, actual) or not _contains(profile, actual):
                raise AppError("denied", "хранилище ask должно оставаться вне проекта и внутри профиля")

    def answer(self, query: str, budget_chars: int = 8000, *, allow_addons: bool = False,
               allow_self_edit: bool = False, target: str | None = None, lookup=None, reference=None,
               file_match=None) -> str:
        if not os.path.isdir(self._project):
            raise AppError("not_found", "корень проекта не найден")
        self._guard_storage()
        with _LOCK:
            from python.substrate.llm import runtime_bindings
            runtime_bindings.register()
            from . import librarian, ml_data
            from python.substrate.store import history_manager
            from python.substrate.engine import gd_api_cache
            if target is not None and not librarian.can_read_project_path(
                    target, self._project, addon_dir=self.addon_dir,
                    allow_addons=allow_addons, allow_self_edit=allow_self_edit):
                raise AppError("denied", "физический путь запроса закрыт политикой проекта")
            previous = ml_data._BASE_OVERRIDE
            previous_history = history_manager._STORAGE_OVERRIDE
            previous_migration = gd_api_cache._migrate_legacy_addon_cache
            try:
                gd_api_cache._migrate_legacy_addon_cache = lambda _addon_dir: None
                history_manager.set_storage_dir(str(self.storage_base))
                history_path = history_manager._STORAGE_OVERRIDE
                if not history_path or os.path.normcase(os.path.abspath(history_path)) != os.path.normcase(str(self.history_dir)):
                    raise AppError("denied", "хранилище истории профиля ask недоступно")
                routed = ml_data.set_storage_base(str(self.storage_base))
                if not routed or os.path.normcase(os.path.abspath(routed)) != os.path.normcase(str(self.log_path.parent)):
                    raise AppError("denied", "хранилище профиля ask недоступно")
                self._guard_storage()
                from python.substrate.fs.project_view import view_addon
                from . import ml_project_index as index
                from .librarian_index import refresh, SupplementalScripts
                cs = SupplementalScripts(index, file_match) if lookup or reference else None
                snapshot_digests = {}
                index_data = None
                with self.view(allow_addons=allow_addons, allow_self_edit=allow_self_edit,
                               indexed=True, suffixes=index.EXTS | {'.godot'}, stable_index=True,
                               supplement=cs, snapshot_digests=snapshot_digests) as root:
                    if self.project_view:
                        self._index_state, index_data = refresh(
                            root, self._index_state, snapshot_digests, with_index=True)
                    policy = dict(addon_dir=view_addon(root, self._project, self.addon_dir),
                                  allow_addons=allow_addons, allow_self_edit=allow_self_edit)
                    if lookup is not None or (cs and cs.files):
                        data = index._load_index(root)
                        rows = data.get('files', [])
                        gameplay = lookup is not None and not _named(query, rows)
                        if gameplay or (reference and cs.files):
                            gd = [] if file_match else [r for r in rows if r.get('path', '').lower().endswith('.gd')]
                            count = max(0, index.MAX_FILES - len(gd))
                            incomplete = cs.incomplete or len(cs.files) > count or (
                                not file_match and bool(data.get('truncated') or len(rows) > index.MAX_FILES))
                            csharp = partial(cs.scripts, count)
                            sources = chain(_scripts(root, gd, librarian, index, policy), csharp())
                            text = lookup(sources, incomplete) if gameplay else reference(sources, incomplete, csharp)
                            if text is not None:
                                kind = 'gameplay' if gameplay else 'csharp'
                                if gameplay:
                                    input_lines = librarian._input_map_lines(root, query)
                                    limit = max(400, budget_chars)
                                    room = limit - len(text) - 1
                                    selected = []
                                    for line in input_lines:
                                        if len(line) + 1 > room:
                                            break
                                        selected.append(line)
                                        room -= len(line) + 1
                                    if len(selected) >= 2:
                                        if len(selected) < len(input_lines) and room >= 34:
                                            selected.append('- … action list limited by response budget')
                                        text = text.rstrip() + '\n' + '\n'.join(selected)
                                librarian._log_query(root, dict(query=query, result=kind, chars=len(text)))
                                return text
                    return librarian.answer(
                        root, query, budget_chars=budget_chars, _index_data=index_data, **policy)
            finally:
                ml_data._BASE_OVERRIDE = previous
                history_manager._STORAGE_OVERRIDE = previous_history
                gd_api_cache._migrate_legacy_addon_cache = previous_migration
