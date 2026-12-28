# -*- coding: utf-8 -*-
"""Refactor file paths across GDScript, C# loaders, scenes, resources and project settings."""

import hashlib
import os
import re
import shutil
import tempfile
import threading

import gd_lint
import history_manager
import librarian
import project_tools
from minilich import ml_project_index
from project_tools import (MoveRecoveryError, _resolve_safe_path,
                           build_diff_preview, can_reference_project_path,
                           can_write_project_path)
from python.kernel.csharp_transfer import guard_csharp_transfer
from python.kernel.errors import AppError
from python.substrate.editing.rename_references import add_csharp_references, reference_patch


_LOCKS = {}
_LOCKS_GUARD = threading.Lock()
_SKIP_DIRS = {".git", ".godot", ".import", "__pycache__", ".agent_history", "addons"}
_MAX_FILE_BYTES = 5 * 1024 * 1024  # 5MB safety limit for text scan
_replace_file = os.replace


class FileRefactorError(ValueError):
    pass


class StaleFileRefactorError(RuntimeError):
    pass


def _project_lock(project_root):
    key = os.path.normcase(os.path.realpath(project_root or "."))
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.RLock())


def _sha256(data):
    return hashlib.sha256(data).hexdigest() if data is not None else ""


def _normalize_godot_path(path):
    p = str(path or "").strip().replace("\\", "/")
    if not p.startswith("res://"):
        raise FileRefactorError("Путь должен начинаться с res://: %s" % path)
    rel = p[6:].strip("/")
    if not rel or any(part in ("", ".", "..") for part in rel.split("/")):
        raise FileRefactorError("Некорректный путь: %s" % path)
    return "res://" + rel


def _is_case_only_rename(old_godot_path, new_godot_path, abs_old=None, abs_new=None):
    """True when the rename changes only the letter case (case-insensitive FS).

    Compares the requested res:// paths: os.path.realpath collapses the on-disk
    casing on Windows, so absolute paths alone cannot detect this.
    """
    def _norm(p):
        return str(p or "").replace(chr(92), "/").removeprefix("res://").strip("/")
    old_rel = _norm(old_godot_path)
    new_rel = _norm(new_godot_path)
    if not old_rel or old_rel == new_rel or old_rel.lower() != new_rel.lower():
        return False
    if abs_old and abs_new:
        try:
            return os.path.samefile(abs_old, abs_new)
        except OSError:
            return False
    return True


def _read_file_text(abs_path):
    with open(abs_path, "rb") as handle:
        raw = handle.read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="replace")
    return raw, text, bom


def find_file_references(project_root, old_godot_path, allow_addons=False,
                         skip_source_check=False, allow_self_edit=False,
                         addon_dir=None):
    """Find all files in project referencing old_godot_path.
    Returns list of dicts: {"path", "absolute", "occurrences", "rel_replaced"}.
    """
    old_godot_path = _normalize_godot_path(old_godot_path)
    abs_old = _resolve_safe_path(project_root, old_godot_path)
    if not skip_source_check and not os.path.isfile(abs_old):
        raise FileNotFoundError("Исходный файл не найден: %s" % old_godot_path)

    old_rel = old_godot_path[6:]
    old_dir = os.path.dirname(old_rel)
    old_name = os.path.basename(old_rel)

    # Regex to match exact "res://path/to/file.ext" in string literals or project.godot
    exact_pattern = re.compile(
        r'(?<=["\'\*])' + re.escape(old_godot_path) + r'(?=["\'\s,\]])'
    )

    references = []
    root_path = os.path.abspath(project_root)

    for root, dirs, files in os.walk(root_path):
        # Exclude directories
        dirs[:] = [d for d in dirs
                   if d not in _SKIP_DIRS
                   or (d.casefold() == "addons" and (allow_addons or allow_self_edit))]

        for filename in files:
            ext = os.path.splitext(filename)[1].lower()
            if ext not in (".gd", ".tscn", ".tres", ".gdshader", ".gdshaderinc") and filename != "project.godot":
                continue

            abs_file = os.path.join(root, filename)
            rel_file = os.path.relpath(abs_file, root_path).replace("\\", "/")
            godot_file = "res://" + rel_file

            if godot_file == old_godot_path:
                continue
            if not can_reference_project_path(
                    godot_file, project_root, allow_addons=allow_addons,
                    allow_self_edit=allow_self_edit, addon_dir=addon_dir):
                continue

            try:
                size = os.path.getsize(abs_file)
                if size > _MAX_FILE_BYTES:
                    continue
                raw, text, bom = _read_file_text(abs_file)
            except Exception:
                continue

            matches = list(exact_pattern.finditer(text))
            rel_matches = []

            # Check relative preloads in .gd scripts
            if ext == ".gd":
                file_dir = os.path.dirname(rel_file)
                try:
                    rel_to_old = os.path.relpath(old_rel, file_dir).replace("\\", "/")
                except ValueError:
                    rel_to_old = None

                if rel_to_old:
                    candidates = [rel_to_old]
                    if not rel_to_old.startswith("."):
                        candidates.append("./" + rel_to_old)
                    for cand in candidates:
                        # Match only in preload/load/extends to prevent false positives
                        rel_pat = re.compile(
                            r'(\b(?:preload|load|extends)\s*\(?\s*["\'])' +
                            re.escape(cand) +
                            r'(["\'])'
                        )
                        for m in rel_pat.finditer(text):
                            rel_matches.append((m.start(0) + len(m.group(1)), m.start(0) + len(m.group(1)) + len(cand), cand))

            total_occurrences = len(matches) + len(rel_matches)
            if total_occurrences > 0:
                references.append({
                    "path": godot_file,
                    "absolute": abs_file,
                    "occurrences": total_occurrences,
                    "exact_matches": len(matches),
                    "rel_matches": rel_matches,
                    "raw": raw,
                    "text": text,
                    "bom": bom,
                })

    return references


def update_internal_relative_paths(text, old_godot_path, new_godot_path, project_root, moved_files_map=None):
    """Updates internal relative imports (preload, load, extends) in a GDScript file
    when the file moves to a different directory.
    Returns: (updated_text, count_of_changes)
    """
    old_rel = old_godot_path[6:].strip("/")
    new_rel = new_godot_path[6:].strip("/")
    old_dir = os.path.dirname(old_rel)
    new_dir = os.path.dirname(new_rel)

    if old_dir == new_dir and not moved_files_map:
        return text, 0

    import_pat = re.compile(r'(\b(?:preload|load|extends)\s*\(?\s*["\'])([^"\']+)(["\'])')
    changes = 0

    def _replace(match):
        nonlocal changes
        prefix = match.group(1)
        raw_path = match.group(2)
        suffix = match.group(3)

        if raw_path.startswith("uid://"):
            return match.group(0)

        if raw_path.startswith("res://"):
            if moved_files_map and raw_path in moved_files_map:
                changes += 1
                return prefix + moved_files_map[raw_path] + suffix
            return match.group(0)

        # Relative path
        target_rel = os.path.normpath(os.path.join(old_dir, raw_path)).replace("\\", "/")
        target_godot = "res://" + target_rel

        if moved_files_map and target_godot in moved_files_map:
            new_target_godot = moved_files_map[target_godot]
            new_target_rel = new_target_godot[6:]
        else:
            new_target_godot = target_godot
            new_target_rel = target_rel

        # Verify existence
        target_abs = _resolve_safe_path(project_root, target_godot)
        if not os.path.isfile(target_abs) and not (moved_files_map and target_godot in moved_files_map):
            return match.group(0)

        # If target is in new_dir or subfolder of new_dir
        if new_target_rel.startswith(new_dir + "/") or os.path.dirname(new_target_rel) == new_dir:
            calc_rel = os.path.relpath(new_target_rel, new_dir).replace("\\", "/")
            if not calc_rel.startswith("."):
                calc_rel = "./" + calc_rel if raw_path.startswith("./") else calc_rel
            new_path_str = calc_rel
        else:
            new_path_str = new_target_godot

        if new_path_str != raw_path:
            changes += 1
            return prefix + new_path_str + suffix
        return match.group(0)

    updated_text = import_pat.sub(_replace, text)
    return updated_text, changes


def _assert_no_agent_tree_relocation(project_root, path, addon_dir):
    """Reject any move that overlaps the server's trusted installation root."""
    if not addon_dir:
        return
    try:
        agent_dir = project_tools.validate_agent_addon_dir(project_root, addon_dir)
        target = _resolve_safe_path(project_root, path)
        agent_real = os.path.normcase(os.path.realpath(agent_dir))
        target_real = os.path.normcase(os.path.realpath(target))
        if (target_real == agent_real or target_real.startswith(agent_real + os.sep)
                or agent_real.startswith(target_real + os.sep)):
            raise FileRefactorError(
                "Directory relocation protected by current access policy (overlaps Godot Agent): %s" % path)
    except (OSError, TypeError, ValueError) as exc:
        if isinstance(exc, FileRefactorError):
            raise
        # An unavailable/invalid trusted root is handled by the caller's
        # per-file policy preflight; do not turn an ordinary alias into authority.


def prepare_directory_relocation(project_root, old_path, new_path,
                                 update_references=True, allow_addons=False,
                                 allow_self_edit=False, addon_dir=None, *, rewrite_csharp=None, omitted=None):
    """Analyze and prepare an atomic directory relocation with reference updates."""
    abs_old = _resolve_safe_path(project_root, old_path)
    abs_new = _resolve_safe_path(project_root, new_path)

    if not os.path.isdir(abs_old):
        raise FileNotFoundError("Исходная папка не найдена: %s" % old_path)

    # Case-only rename (res://chars -> res://Chars) on a case-insensitive FS
    # targets the SAME directory: realpath collapses both paths to the on-disk
    # casing, so the guards below would see the source itself. It is neither
    # self-nesting nor a destination conflict.
    case_only = _is_case_only_rename(old_path, new_path, abs_old, abs_new)

    # Never move a directory into itself or its own subdirectory: the final
    # cleanup of the old tree would wipe the freshly moved files.
    old_dir_norm = os.path.normcase(os.path.abspath(abs_old))
    new_dir_norm = os.path.normcase(os.path.abspath(abs_new))
    try:
        nested = os.path.commonpath((old_dir_norm, new_dir_norm)) == old_dir_norm
    except ValueError:
        nested = False
    if nested and not case_only:
        raise FileRefactorError(
            "Нельзя переместить папку внутрь самой себя: %s -> %s" % (old_path, new_path)
        )

    if os.path.exists(abs_new) and not case_only:
        raise FileExistsError("Целевая папка уже существует: %s" % new_path)

    for candidate_path in (old_path, new_path):
        _assert_no_agent_tree_relocation(project_root, candidate_path, addon_dir)
        if not can_write_project_path(
                candidate_path, project_root, allow_addons=allow_addons,
                allow_self_edit=allow_self_edit, addon_dir=addon_dir):
            raise FileRefactorError(
                "Путь защищён текущей политикой доступа: %s" % candidate_path)

    moved_files_map = {}
    import_files_map = {}
    prefix = old_path[6:].rstrip('/') + '/'
    if omitted and any(path.startswith(prefix) for path in omitted):
        raise AppError('invalid_input', 'Неполный обход каталога: нельзя исключить пропущенные скрипты C#.')
    for root, dirs, filenames in os.walk(abs_old):
        if any(d in _SKIP_DIRS and not (d == 'addons' and (allow_addons or allow_self_edit)) for d in dirs):
            raise AppError('invalid_input', 'Вложенный каталог исключён из переноса: невозможно проверить C#.')
        for fn in filenames:
            f_abs = os.path.join(root, fn)
            rel_in_old = os.path.relpath(f_abs, abs_old).replace("\\", "/")
            f_old_godot = old_path.rstrip("/") + "/" + rel_in_old
            f_new_godot = new_path.rstrip("/") + "/" + rel_in_old
            # The judge can prepare a refactor from an already materialized view.
            if not update_references:
                guard_csharp_transfer(f_old_godot, f_new_godot, ())
            # Preflight every source and destination file before reading or
            # preparing any write.  Never silently omit a protected file from
            # a directory move.
            for candidate in (f_old_godot, f_new_godot):
                if not can_write_project_path(
                        candidate, project_root, allow_addons=allow_addons,
                        allow_self_edit=allow_self_edit, addon_dir=addon_dir):
                    raise FileRefactorError(
                        "Путь защищён текущей политикой доступа: %s" % candidate)
            ext = os.path.splitext(fn)[1].lower()
            if ext == ".uid":
                continue
            if ext == ".import":
                import_files_map[f_old_godot] = f_new_godot
            else:
                moved_files_map[f_old_godot] = f_new_godot

    if not moved_files_map and not import_files_map:
        raise FileRefactorError("Папка %s не содержит подходящих файлов для перемещения" % old_path)

    files_to_modify = []
    total_refs = 0

    old_prefix = old_path.rstrip("/") + "/"
    new_prefix = new_path.rstrip("/") + "/"
    old_no_slash = old_path.rstrip("/")
    new_no_slash = new_path.rstrip("/")
    dir_pat = re.compile(r'(?<=["\'\*])' + re.escape(old_prefix) + r'([^"\'\s,\]]*)(?=["\'\s,\]])')
    exact_dir_pat = re.compile(r'(?<=["\'\*])' + re.escape(old_no_slash) + r'(?=["\'\s,\]])')

    # 1. Process each moved file
    for f_old, f_new in sorted(moved_files_map.items()):
        f_abs_old = _resolve_safe_path(project_root, f_old)
        f_abs_new = _resolve_safe_path(project_root, f_new)
        source_raw, source_text, source_bom = _read_file_text(f_abs_old)
        source_hash = _sha256(source_raw)

        after_bytes = source_raw
        internal_changes = 0

        if f_old.lower().endswith(".gd"):
            mod_text, internal_changes = update_internal_relative_paths(
                source_text, f_old, f_new, project_root, moved_files_map=moved_files_map
            )
            mod_text, c1 = dir_pat.subn(new_prefix + r'\1', mod_text)
            mod_text, c2 = exact_dir_pat.subn(new_no_slash, mod_text)
            internal_changes += (c1 + c2)
            if internal_changes > 0:
                lint_errors = gd_lint.lint_gdscript(mod_text)
                if lint_errors:
                    raise FileRefactorError(
                        "После обновления путей в %s обнаружена синтаксическая ошибка: %s"
                        % (f_old, lint_errors[0])
                    )
                after_bytes = (b"\xef\xbb\xbf" if source_bom else b"") + mod_text.encode("utf-8")
                move_diff = build_diff_preview(source_text, mod_text)
                move_diff["action"] = "move_file"
                move_diff["path"] = f_old
                move_diff["dest"] = f_new
                move_diff["lines"].insert(0, {"type": "info", "text": "Файл перемещён в %s (обновлено путей: %d)" % (f_new, internal_changes)})
            else:
                move_diff = {
                    "path": f_old,
                    "action": "move_file",
                    "dest": f_new,
                    "lines": [{"type": "info", "text": "Файл перемещён в %s" % f_new}],
                }
        elif f_old.lower().endswith((".tscn", ".tres")):
            mod_text = source_text
            tscn_changes = 0
            for old_target, new_target in moved_files_map.items():
                pat = re.compile(r'(?<=["\'\*])' + re.escape(old_target) + r'(?=["\'\s,\]])')
                mod_text, c = pat.subn(new_target, mod_text)
                tscn_changes += c
            mod_text, c1 = dir_pat.subn(new_prefix + r'\1', mod_text)
            mod_text, c2 = exact_dir_pat.subn(new_no_slash, mod_text)
            internal_changes = tscn_changes + c1 + c2
            if internal_changes > 0:
                after_bytes = (b"\xef\xbb\xbf" if source_bom else b"") + mod_text.encode("utf-8")
                move_diff = build_diff_preview(source_text, mod_text)
                move_diff["action"] = "move_file"
                move_diff["path"] = f_old
                move_diff["dest"] = f_new
                move_diff["lines"].insert(0, {"type": "info", "text": "Файл перемещён в %s (обновлено ссылок: %d)" % (f_new, internal_changes)})
            else:
                move_diff = {
                    "path": f_old,
                    "action": "move_file",
                    "dest": f_new,
                    "lines": [{"type": "info", "text": "Файл перемещён в %s" % f_new}],
                }
        else:
            move_diff = {
                "path": f_old,
                "action": "move_file",
                "dest": f_new,
                "lines": [{"type": "info", "text": "Файл перемещён в %s" % f_new}],
            }

        files_to_modify.append({
            "action": "move_file",
            "path": f_old,
            "dest": f_new,
            "absolute": f_abs_old,
            "dest_absolute": f_abs_new,
            "before_hash": source_hash,
            "before_bytes": source_raw,
            "after_bytes": after_bytes,
            "diff": move_diff,
            "occurrences": internal_changes,
        })
        total_refs += internal_changes

    # 2. Process companion .import files
    for imp_old, imp_new in sorted(import_files_map.items()):
        imp_abs_old = _resolve_safe_path(project_root, imp_old)
        imp_abs_new = _resolve_safe_path(project_root, imp_new)
        imp_raw, imp_text, imp_bom = _read_file_text(imp_abs_old)
        imp_hash = _sha256(imp_raw)

        # Corresponding asset paths (strip .import)
        asset_old = imp_old[:-7] if imp_old.endswith(".import") else imp_old
        asset_new = imp_new[:-7] if imp_new.endswith(".import") else imp_new

        mod_imp_text = re.sub(
            r'(\bsource_file\s*=\s*["\'])' + re.escape(asset_old) + r'(["\'])',
            r'\g<1>' + asset_new + r'\2',
            imp_text
        )
        if mod_imp_text != imp_text:
            imp_after_bytes = (b"\xef\xbb\xbf" if imp_bom else b"") + mod_imp_text.encode("utf-8")
        else:
            imp_after_bytes = imp_raw

        imp_diff = build_diff_preview(imp_text, mod_imp_text)
        imp_diff["action"] = "move_file"
        imp_diff["path"] = imp_old
        imp_diff["dest"] = imp_new
        imp_diff["lines"].insert(0, {"type": "info", "text": "Файл импорта (.import) перемещён в %s" % imp_new})

        files_to_modify.append({
            "action": "move_file",
            "path": imp_old,
            "dest": imp_new,
            "absolute": imp_abs_old,
            "dest_absolute": imp_abs_new,
            "before_hash": imp_hash,
            "before_bytes": imp_raw,
            "after_bytes": imp_after_bytes,
            "diff": imp_diff,
            "occurrences": 1 if mod_imp_text != imp_text else 0,
            "is_companion": True,
        })

    # 3. External reference updates across project
    if update_references:
        external_refs = {}
        for f_old, f_new in moved_files_map.items():
            refs = find_file_references(
                project_root, f_old, allow_addons=allow_addons,
                allow_self_edit=allow_self_edit, addon_dir=addon_dir)
            for r in refs:
                if r["path"] in moved_files_map:
                    continue
                if r["path"] not in external_refs:
                    external_refs[r["path"]] = {
                        "path": r["path"],
                        "absolute": r["absolute"],
                        "raw": r["raw"],
                        "text": r["text"],
                        "bom": r["bom"],
                        "replacements": [],
                    }
                exact_pat = re.compile(r'(?<=["\'\*])' + re.escape(f_old) + r'(?=["\'\s,\]])')
                external_refs[r["path"]]["replacements"].append(("exact", exact_pat, f_new, r["exact_matches"]))
                if r.get("rel_matches"):
                    external_refs[r["path"]]["replacements"].append(("rel", r["rel_matches"], f_new, len(r["rel_matches"])))

        # Also search project files for directory path references (e.g. res://enemies or res://enemies/)
        root_path = os.path.abspath(project_root)
        for root, dirs, files in os.walk(root_path):
            dirs[:] = [d for d in dirs
                       if d not in _SKIP_DIRS
                       or (d.casefold() == "addons" and (allow_addons or allow_self_edit))]
            for filename in files:
                ext = os.path.splitext(filename)[1].lower()
                if ext not in (".gd", ".tscn", ".tres", ".gdshader", ".gdshaderinc") and filename != "project.godot":
                    continue
                abs_f = os.path.join(root, filename)
                godot_file = "res://" + os.path.relpath(abs_f, root_path).replace("\\", "/")
                if godot_file in moved_files_map or godot_file.startswith(old_prefix):
                    continue
                if not can_reference_project_path(
                        godot_file, project_root, allow_addons=allow_addons,
                        allow_self_edit=allow_self_edit, addon_dir=addon_dir):
                    continue
                if godot_file not in external_refs:
                    try:
                        raw, text, bom = _read_file_text(abs_f)
                    except Exception:
                        continue
                    if dir_pat.search(text) or exact_dir_pat.search(text):
                        external_refs[godot_file] = {
                            "path": godot_file,
                            "absolute": abs_f,
                            "raw": raw,
                            "text": text,
                            "bom": bom,
                            "replacements": [],
                        }

        for path, data in external_refs.items():
            before_text = data["text"]
            after_text = before_text
            file_occurrences = 0

            # Apply ALL relative replacements in one globally offset-sorted
            # pass: per-item sorting breaks offsets when a replacement changes
            # the string length before another item's match (audit 2.4).
            rel_ops = []
            for kind, item, f_new, count in data["replacements"]:
                if kind == "rel":
                    for start, end, _cand in item:
                        rel_ops.append((start, end, f_new))
                    file_occurrences += count
            for start, end, f_new in sorted(rel_ops, key=lambda op: op[0], reverse=True):
                after_text = after_text[:start] + f_new + after_text[end:]

            for kind, pat, f_new, count in data["replacements"]:
                if kind == "exact":
                    after_text, c = pat.subn(f_new, after_text)
                    file_occurrences += c

            after_text, c1 = dir_pat.subn(new_prefix + r'\1', after_text)
            after_text, c2 = exact_dir_pat.subn(new_no_slash, after_text)
            file_occurrences += (c1 + c2)

            if after_text != before_text:
                if path.lower().endswith(".gd"):
                    lint_errors = gd_lint.lint_gdscript(after_text)
                    if lint_errors:
                        raise FileRefactorError(
                            "После обновления ссылки в %s обнаружена синтаксическая ошибка: %s"
                            % (path, lint_errors[0])
                        )
                files_to_modify.append(reference_patch(data, after_text, file_occurrences))
                total_refs += file_occurrences
        count, csharp_sources = add_csharp_references(
            files_to_modify, project_root, moved_files_map, allow_addons, allow_self_edit, addon_dir, rewrite_csharp,
            directory=(old_no_slash, new_no_slash), omitted=omitted)
        total_refs += count

    return {
        "action": "rename_file",
        "is_directory": True,
        "csharp_sources": csharp_sources if update_references else None,
        "old_path": old_path,
        "new_path": new_path,
        "moved_files": moved_files_map,
        "files": files_to_modify,
        "reference_count": total_refs,
        "affected_paths": [item.get("dest", item["path"]) for item in files_to_modify],
    }


def prepare_file_rename(project_root, old_godot_path, new_godot_path,
                        update_references=True, allow_addons=False,
                        allow_self_edit=False, addon_dir=None, *, rewrite_csharp=None, omitted=None):
    """Analyze and prepare an atomic file or directory rename/move with reference updates.
    Returns a prepared transaction dictionary with diffs.
    """
    old_path = _normalize_godot_path(old_godot_path)
    new_path = _normalize_godot_path(new_godot_path)

    if not update_references or not (old_path.endswith('.cs') and new_path.endswith('.cs')):
        guard_csharp_transfer(old_path, new_path, ())

    if old_path == new_path:
        raise FileRefactorError("Новый путь совпадает со старым: %s" % old_path)

    abs_old = _resolve_safe_path(project_root, old_path)
    abs_new = _resolve_safe_path(project_root, new_path)

    if os.path.isdir(abs_old):
        return prepare_directory_relocation(
            project_root, old_path, new_path,
            update_references=update_references, allow_addons=allow_addons,
            allow_self_edit=allow_self_edit, addon_dir=addon_dir, rewrite_csharp=rewrite_csharp, omitted=omitted
        )

    if not os.path.isfile(abs_old):
        raise FileNotFoundError("Исходный файл не найден: %s" % old_path)

    if os.path.exists(abs_new) and not _is_case_only_rename(old_path, new_path, abs_old, abs_new):
        raise FileExistsError("Целевой файл уже существует: %s" % new_path)

    for candidate_path in (old_path, new_path):
        if not can_write_project_path(
                candidate_path, project_root, allow_addons=allow_addons,
                allow_self_edit=allow_self_edit, addon_dir=addon_dir):
            raise FileRefactorError(
                "Путь защищён текущей политикой доступа: %s" % candidate_path)

    if os.path.normcase(abs_old) == os.path.normcase(os.path.realpath(os.path.join(project_root, "project.godot"))):
        raise FileRefactorError("Нельзя переименовывать project.godot")

    if old_path.lower().endswith(".import"):
        asset_path = old_path[:-7]
        if os.path.isfile(_resolve_safe_path(project_root, asset_path)):
            raise FileRefactorError(
                "Не следует переименовывать файл .import напрямую. Переименуйте сам ассет (%s), и его .import обновится автоматически."
                % asset_path
            )

    if old_path.lower().endswith(".uid"):
        source_file = old_path[:-4]
        if os.path.isfile(_resolve_safe_path(project_root, source_file)):
            raise FileRefactorError(
                "Не следует переименовывать файл .uid напрямую. Переименуйте сам файл (%s), и его .uid обновится автоматически."
                % source_file
            )

    source_raw, source_text, source_bom = _read_file_text(abs_old)
    source_hash = _sha256(source_raw)

    after_bytes = source_raw
    internal_changes = 0
    old_dir = os.path.dirname(old_path[6:])
    new_dir = os.path.dirname(new_path[6:])
    companion_script = None
    if old_path.lower().endswith(".tscn"):
        script_match = re.search(r'\[ext_resource\s+[^\]]*type="Script"[^\]]*path="([^"]+)"', source_text)
        if script_match:
            companion_script = script_match.group(1)

    if old_dir != new_dir and old_path.lower().endswith(".gd"):
        mod_text, internal_changes = update_internal_relative_paths(
            source_text, old_path, new_path, project_root
        )
        if internal_changes > 0:
            lint_errors = gd_lint.lint_gdscript(mod_text)
            if lint_errors:
                raise FileRefactorError(
                    "После обновления внутренних путей в %s обнаружена синтаксическая ошибка: %s"
                    % (old_path, lint_errors[0])
                )
            after_bytes = (b"\xef\xbb\xbf" if source_bom else b"") + mod_text.encode("utf-8")
            move_diff = build_diff_preview(source_text, mod_text)
            move_diff["action"] = "move_file"
            move_diff["path"] = old_path
            move_diff["dest"] = new_path
            move_diff["lines"].insert(0, {"type": "info", "text": "Файл перемещён в %s (обновлено внутренних путей: %d)" % (new_path, internal_changes)})
        else:
            move_diff = {
                "path": old_path,
                "action": "move_file",
                "dest": new_path,
                "lines": [{"type": "info", "text": "Файл перемещён в %s" % new_path}],
            }
    else:
        move_diff = {
            "path": old_path,
            "action": "move_file",
            "dest": new_path,
            "lines": [{"type": "info", "text": "Файл перемещён в %s" % new_path}],
        }

    files_to_modify = [{
        "action": "move_file",
        "path": old_path,
        "dest": new_path,
        "absolute": abs_old,
        "dest_absolute": abs_new,
        "before_hash": source_hash,
        "before_bytes": source_raw,
        "after_bytes": after_bytes,
        "diff": move_diff,
        "occurrences": internal_changes,
    }]

    total_refs = internal_changes

    # Companion .import file support
    abs_old_import = abs_old + ".import"
    abs_new_import = abs_new + ".import"
    old_import_path = old_path + ".import"
    new_import_path = new_path + ".import"

    if os.path.isfile(abs_old_import):
        if os.path.exists(abs_new_import) and not _is_case_only_rename(
                old_import_path, new_import_path, abs_old_import, abs_new_import):
            raise FileExistsError("Целевой файл .import уже существует: %s" % new_import_path)

        imp_raw, imp_text, imp_bom = _read_file_text(abs_old_import)
        imp_hash = _sha256(imp_raw)
        mod_imp_text = re.sub(
            r'(\bsource_file\s*=\s*["\'])' + re.escape(old_path) + r'(["\'])',
            r'\g<1>' + new_path + r'\2',
            imp_text
        )
        if mod_imp_text != imp_text:
            imp_after_bytes = (b"\xef\xbb\xbf" if imp_bom else b"") + mod_imp_text.encode("utf-8")
        else:
            imp_after_bytes = imp_raw

        imp_diff = build_diff_preview(imp_text, mod_imp_text)
        imp_diff["action"] = "move_file"
        imp_diff["path"] = old_import_path
        imp_diff["dest"] = new_import_path
        imp_diff["lines"].insert(0, {"type": "info", "text": "Файл импорта (.import) перемещён в %s" % new_import_path})

        files_to_modify.append({
            "action": "move_file",
            "path": old_import_path,
            "dest": new_import_path,
            "absolute": abs_old_import,
            "dest_absolute": abs_new_import,
            "before_hash": imp_hash,
            "before_bytes": imp_raw,
            "after_bytes": imp_after_bytes,
            "diff": imp_diff,
            "occurrences": 1 if mod_imp_text != imp_text else 0,
            "is_companion": True,
        })

    abs_old_uid = abs_old + ".uid"
    abs_new_uid = abs_new + ".uid"
    new_uid_path = new_path + ".uid"
    if os.path.isfile(abs_old_uid) and os.path.exists(abs_new_uid) and not _is_case_only_rename(
            old_path + ".uid", new_path + ".uid", abs_old_uid, abs_new_uid):
        raise FileExistsError("Целевой файл .uid уже существует: %s" % new_uid_path)

    if update_references:
        references = find_file_references(
            project_root, old_path, allow_addons=allow_addons,
            allow_self_edit=allow_self_edit, addon_dir=addon_dir)
        exact_pattern = re.compile(
            r'(?<=["\'\*])' + re.escape(old_path) + r'(?=["\'\s,\]])'
        )

        for ref in references:
            before_text = ref["text"]
            after_text = before_text

            if ref.get("rel_matches"):
                for start, end, _cand in sorted(ref["rel_matches"], key=lambda x: x[0], reverse=True):
                    after_text = after_text[:start] + new_path + after_text[end:]

            after_text = exact_pattern.sub(new_path, after_text)

            if ref["path"].lower().endswith(".gd"):
                lint_errors = gd_lint.lint_gdscript(after_text)
                if lint_errors:
                    raise FileRefactorError(
                        "После обновления ссылки в %s обнаружена синтаксическая ошибка: %s"
                        % (ref["path"], lint_errors[0])
                    )

            files_to_modify.append(reference_patch(ref, after_text, ref["occurrences"]))
            total_refs += ref["occurrences"]
        count, csharp_sources = add_csharp_references(
            files_to_modify, project_root, {old_path: new_path}, allow_addons, allow_self_edit, addon_dir, rewrite_csharp,
            omitted=omitted)
        total_refs += count

    return {
        "action": "rename_file",
        "old_path": old_path,
        "new_path": new_path,
        "companion_script": companion_script,
        "csharp_sources": csharp_sources if update_references else None,
        "update_references": update_references,
        "files": files_to_modify,
        "reference_count": total_refs,
        "affected_paths": [item.get("dest", item["path"]) for item in files_to_modify],
    }


def apply_prepared_file_rename(project_root, prepared, chat_id=None, chat_title=None,
                               chain_id=None, allow_addons=False,
                               allow_self_edit=False, addon_dir=None):
    """Atomically applies prepared file rename/relocation and reference updates.
    Records change in history_manager and supports single-click rollback.
    """
    files = prepared.get("files") or []
    if not files:
        raise FileRefactorError("Подготовленная транзакция не содержит операций")

    old_path = prepared["old_path"]
    new_path = prepared["new_path"]
    is_directory = bool(prepared.get("is_directory", False))

    # Case-only directory rename (res://chars -> res://Chars): on a
    # case-insensitive FS both paths are the same directory entry, so the
    # per-file moves below cannot express the rename — the directory entry
    # itself must be renamed once, and the files only get content updates.
    dir_case_only = False
    abs_old_dir = abs_new_dir = None
    if is_directory:
        _assert_no_agent_tree_relocation(project_root, old_path, addon_dir)
        _assert_no_agent_tree_relocation(project_root, new_path, addon_dir)
        abs_old_dir = _resolve_safe_path(project_root, old_path)
        abs_new_dir = _resolve_safe_path(project_root, new_path)
        dir_case_only = _is_case_only_rename(old_path, new_path, abs_old_dir, abs_new_dir)

    with _project_lock(project_root):
        # Freshness and policy checks happen together before the first write.
        for item in files:
            policy_paths = [item.get("path") or ""]
            if item.get("action") == "move_file":
                policy_paths.append(item.get("dest") or "")
            for candidate in policy_paths:
                if not candidate:
                    continue
                if is_directory:
                    _assert_no_agent_tree_relocation(
                        project_root, candidate, addon_dir)
                if item.get("action") == "move_file":
                    allowed = can_write_project_path(
                        candidate, project_root, allow_addons=allow_addons,
                        allow_self_edit=allow_self_edit, addon_dir=addon_dir)
                else:
                    allowed = can_reference_project_path(
                        candidate, project_root, allow_addons=allow_addons,
                        allow_self_edit=allow_self_edit, addon_dir=addon_dir)
                if not allowed:
                    raise FileRefactorError(
                        "Путь защищён текущей политикой доступа: %s" % candidate)
            if item.get("action") == "move_file":
                if not os.path.isfile(item["absolute"]):
                    raise StaleFileRefactorError("Исходный файл больше не существует: %s" % item["path"])
                with open(item["absolute"], "rb") as h:
                    if _sha256(h.read()) != item["before_hash"]:
                        raise StaleFileRefactorError("Исходный файл изменился: %s" % item["path"])
                if os.path.exists(item["dest_absolute"]) and not _is_case_only_rename(
                        item["path"], item["dest"], item["absolute"], item["dest_absolute"]):
                    raise FileExistsError("Целевой файл уже появился: %s" % item["dest"])
            elif item.get("action") == "patch_file":
                if not os.path.isfile(item["absolute"]):
                    raise StaleFileRefactorError("Файл со ссылками удалён: %s" % item["path"])
                with open(item["absolute"], "rb") as h:
                    if _sha256(h.read()) != item["before_hash"]:
                        raise StaleFileRefactorError("Файл изменился после предпросмотра: %s" % item["path"])

        # 2. Prepare states for history_manager
        states = []
        batch_paths = []

        for item in files:
            if item.get("action") == "move_file":
                src_path = item["path"]
                dst_path = item["dest"]
                src_abs = item["absolute"]
                has_uid = os.path.isfile(src_abs + ".uid")
                case_only = _is_case_only_rename(src_path, dst_path, src_abs, item["dest_absolute"])

                if dir_case_only:
                    # Directory case-only rename: the file stays in place (same
                    # physical entry — the directory-entry rename below covers
                    # the res:// casing, .uid companions included). Record a
                    # plain content state so rollback restores the bytes.
                    states.append({"path": src_path, "before_bytes": item["before_bytes"],
                                   "after_bytes": item["after_bytes"]})
                    batch_paths.append(src_path)
                elif case_only:
                    # Same physical file on a case-insensitive FS: record a single
                    # entry with a rename marker instead of delete+create states.
                    states.append({"path": src_path, "before_bytes": b"", "after_bytes": b"",
                                   "case_only_dest": dst_path})
                    batch_paths.append(src_path)
                    if has_uid:
                        states.append({"path": src_path + ".uid", "before_bytes": b"", "after_bytes": b"",
                                       "case_only_dest": dst_path + ".uid"})
                        batch_paths.append(src_path + ".uid")
                else:
                    states.append({"path": src_path, "before_bytes": b"", "after_bytes": None})
                    states.append({"path": dst_path, "before_bytes": None, "after_bytes": b""})
                    batch_paths.extend([src_path, dst_path])

                    if has_uid:
                        states.append({"path": src_path + ".uid", "before_bytes": b"", "after_bytes": None})
                        states.append({"path": dst_path + ".uid", "before_bytes": None, "after_bytes": b""})
                        batch_paths.extend([src_path + ".uid", dst_path + ".uid"])

            elif item.get("action") == "external_move_record":
                # The move already happened outside (FileSystemDock); only
                # journal a rollback anchor - nothing to execute on disk.
                states.append({
                    "path": item["path"],
                    "before_bytes": None,
                    "after_bytes": None,
                    "external_move_dest": item["dest"],
                    "external_move_is_dir": bool(item.get("is_directory")),
                })
                batch_paths.append(item["path"])

            elif item.get("action") == "patch_file":
                states.append({
                    "path": item["path"],
                    "before_bytes": item["before_bytes"],
                    "after_bytes": item["after_bytes"],
                })
                batch_paths.append(item["path"])

        if dir_case_only:
            # Journal the directory-entry rename itself: rollback restores the
            # old letter casing via the case_only_dest marker (file contents
            # are covered by the content states above). before/after are None
            # so no snapshot is taken of a directory.
            states.append({"path": old_path, "before_bytes": None, "after_bytes": None,
                           "case_only_dest": new_path})
            batch_paths.append(old_path)

        batch_paths = list(dict.fromkeys(batch_paths))

        entry_id = history_manager.record_batch_change(
            project_root, "rename_file", batch_paths,
            chat_id=chat_id, chat_title=chat_title, states=states,
            chain_id=chain_id
        )

        temps = []
        content_writes = []
        moved_items = []
        case_tx = None

        try:
            if dir_case_only:
                # Keep the parent-casing transaction open until the journal
                # commit succeeds. The directory leaf is added as the next
                # tracked operation, so rollback is strictly newest-first.
                case_old_rel = old_path.removeprefix("res://").strip("/")
                case_new_rel = new_path.removeprefix("res://").strip("/")
                case_tx = project_tools.begin_case_only_dir_casing(
                    project_root, case_old_rel, case_new_rel)

            # 3. Write patch files using safe temp replacement
            for item in files:
                if item.get("action") == "patch_file":
                    parent = os.path.dirname(item["absolute"])
                    os.makedirs(parent, exist_ok=True)
                    fd, temp_path = tempfile.mkstemp(prefix=".agent_refactor_", dir=parent)
                    with os.fdopen(fd, "wb") as h:
                        h.write(item["after_bytes"])
                        h.flush()
                        os.fsync(h.fileno())
                    temps.append((temp_path, item["absolute"]))

            for temp_path, target_path in temps:
                patch_item = next(item for item in files
                                 if item.get("action") == "patch_file"
                                 and item.get("absolute") == target_path)
                content_writes.append((target_path, patch_item["before_bytes"]))
                _replace_file(temp_path, target_path)

            # 4. Move target files + uid, and write updated content if after_bytes differs
            for item in files:
                if item.get("action") == "move_file":
                    if dir_case_only:
                        # Same physical file (and .uid companion): nothing to
                        # move — the single directory rename below fixes the
                        # casing. Only the content may change (internal refs,
                        # .import source_file).
                        if item.get("after_bytes") is not None and item.get("after_bytes") != item.get("before_bytes"):
                            content_writes.append((item["absolute"], item["before_bytes"]))
                            with open(item["absolute"], "wb") as h:
                                h.write(item["after_bytes"])
                                h.flush()
                                os.fsync(h.fileno())
                        continue
                    project_tools.move_project_file(project_root, item["path"], item["dest"])
                    moved_items.append((item["dest"], item["path"]))
                    if item.get("after_bytes") is not None and item.get("after_bytes") != item.get("before_bytes"):
                        content_writes.append((item["dest_absolute"], item["before_bytes"]))
                        with open(item["dest_absolute"], "wb") as h:
                            h.write(item["after_bytes"])
                            h.flush()
                            os.fsync(h.fileno())

            # If directory move, clean up the old directory tree.
            if is_directory:
                if dir_case_only:
                    # The parent transaction deliberately excludes the leaf;
                    # append the final case-only directory rename to it.
                    old_leaf = case_old_rel.split("/")[-1]
                    new_leaf = case_new_rel.split("/")[-1]
                    case_tx.rename(
                        os.path.join(case_tx.new_parent, old_leaf),
                        os.path.join(case_tx.new_parent, new_leaf))
                abs_old_dir = _resolve_safe_path(project_root, old_path)
                abs_new_dir = _resolve_safe_path(project_root, new_path)
                # Never delete the directory we just moved files into.
                try:
                    nested_cleanup = os.path.commonpath((
                        os.path.normcase(os.path.abspath(abs_old_dir)),
                        os.path.normcase(os.path.abspath(abs_new_dir)),
                    )) == os.path.normcase(os.path.abspath(abs_old_dir))
                except ValueError:
                    nested_cleanup = False
                if not nested_cleanup:
                    # Remove only directories left empty by the move; files
                    # outside the relocation map must survive (no data loss).
                    for root_d, subdirs, _files in os.walk(abs_old_dir, topdown=False):
                        for sub in subdirs:
                            try:
                                os.rmdir(os.path.join(root_d, sub))
                            except OSError:
                                pass
                    try:
                        os.rmdir(abs_old_dir)
                    except OSError:
                        pass

            # 5. Commit change to history, then finalize the casing
            # transaction.  A commit failure must still be able to roll back
            # both the leaf and all parent components.
            history_manager.commit_change(project_root, entry_id)
            if case_tx is not None:
                case_tx.commit()

        except Exception as exc:
            # Compensation is itself fallible.  Only remove the reservation
            # after every inverse filesystem/content operation succeeded.
            recovery_errors = []
            case_rollback_failed = False
            if isinstance(exc, MoveRecoveryError):
                # A lower-level move already reported that its own recovery
                # could not restore the filesystem.  Keep the journal anchor.
                recovery_errors.append(exc)

            if case_tx is not None:
                try:
                    case_tx.rollback()
                except Exception as recovery_error:
                    recovery_errors.append(recovery_error)
                    # Once the structural inverse failed, later content/file
                    # compensations could write through an unknown alias and
                    # destroy the evidence needed for manual recovery.
                    case_rollback_failed = True

            if not case_rollback_failed:
                # Content writes happened after file moves, so restore them
                # before moving files back. This is the inverse of the apply
                # order and keeps every compensation step deterministic.
                for target_path, before_bytes in reversed(content_writes):
                    try:
                        with open(target_path, "wb") as h:
                            h.write(before_bytes)
                            h.flush()
                            os.fsync(h.fileno())
                    except Exception as recovery_error:
                        recovery_errors.append(recovery_error)

                for dst, src in reversed(moved_items):
                    try:
                        project_tools.move_project_file(project_root, dst, src)
                    except Exception as recovery_error:
                        recovery_errors.append(recovery_error)

            if recovery_errors:
                recovery = MoveRecoveryError(
                    "Не удалось полностью откатить переименование; исходная ошибка: %s; "
                    "ошибки компенсации: %r; ручное восстановление требуется для путей "
                    "%r -> %r; project_root=%s; файлы и snapshots сохранены; "
                    "journal_entry_id=%s"
                    % (exc, recovery_errors, old_path, new_path,
                       os.path.abspath(project_root), entry_id)
                )
                recovery.journal_entry_id = entry_id
                raise recovery from exc

            history_manager.abort_change(project_root, entry_id)
            raise

        finally:
            for temp_path, _ in temps:
                try:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                except OSError:
                    pass

        # Update index
        changed_paths = [item["dest"] for item in files if item.get("action") == "move_file"] + [
            item["path"] for item in files if item.get("action") == "patch_file"
        ]
        deleted_paths = [item["path"] for item in files if item.get("action") == "move_file"]
        try:
            librarian.note_files_changed(project_root, changed_paths, deleted=deleted_paths)
        except Exception:
            pass
        try:
            ml_project_index.update_entries(project_root, changed_rels=changed_paths)
        except Exception:
            pass

        return {
            "entry_id": entry_id,
            "old_path": old_path,
            "new_path": new_path,
            "is_directory": is_directory,
            "changed_paths": changed_paths,
            "reference_count": prepared.get("reference_count", 0),
            "file_count": len(files),
        }


def sync_references_after_external_move(project_root, old_path, new_path,
                                        is_directory=False, allow_addons=False,
                                        chat_id=None, chat_title=None,
                                        allow_self_edit=False, addon_dir=None):
    """Synchronizes references across project after a file or directory was moved externally (e.g. by FileSystemDock).
    Atomically updates string references in .gd, .tscn, .tres, project.godot,
    refreshes relative imports inside moved files, fixes companion .import
    files, and records everything in history_manager — including a rollback
    anchor that moves the file/directory BACK to old_path (audit 1.1).

    The whole scan+apply runs under the project lock: Godot fires files_moved
    per file and the panel posts them in parallel — scanning before taking the
    lock made the second request fail with StaleFileRefactorError (audit 1.4).
    """
    with _project_lock(project_root):
        return _sync_references_after_external_move_impl(
            project_root, old_path, new_path,
            is_directory=is_directory, allow_addons=allow_addons,
            chat_id=chat_id, chat_title=chat_title,
            allow_self_edit=allow_self_edit, addon_dir=addon_dir)


def _sync_references_after_external_move_impl(project_root, old_path, new_path,
                                              is_directory=False, allow_addons=False,
                                              chat_id=None, chat_title=None,
                                              allow_self_edit=False, addon_dir=None):
    """Lock-held implementation of sync_references_after_external_move."""
    old_path = _normalize_godot_path(old_path)
    new_path = _normalize_godot_path(new_path)
    if old_path == new_path:
        return {
            "ok": True,
            "entry_id": None,
            "old_path": old_path,
            "new_path": new_path,
            "is_directory": is_directory,
            "reference_count": 0,
            "file_count": 0,
            "changed_paths": [],
        }

    for candidate_path in (old_path, new_path):
        if not can_write_project_path(
                candidate_path, project_root, allow_addons=allow_addons,
                allow_self_edit=allow_self_edit, addon_dir=addon_dir):
            raise FileRefactorError(
                "Путь защищён текущей политикой доступа: %s" % candidate_path)

    files_to_modify = []
    total_refs = 0
    abs_old = _resolve_safe_path(project_root, old_path)
    abs_new = _resolve_safe_path(project_root, new_path)
    dir_mode = bool(is_directory) or (not os.path.isfile(abs_new) and os.path.isdir(abs_new))

    # 1. If directory
    if dir_mode:
        old_prefix = old_path.rstrip("/") + "/"
        new_prefix = new_path.rstrip("/") + "/"
        old_no_slash = old_path.rstrip("/")
        new_no_slash = new_path.rstrip("/")
        dir_pat = re.compile(r'(?<=["\'\*])' + re.escape(old_prefix) + r'([^"\'\s,\]]*)(?=["\'\s,\]])')
        exact_dir_pat = re.compile(r'(?<=["\'\*])' + re.escape(old_no_slash) + r'(?=["\'\s,\]])')

        # Map every file of the moved tree (it already sits at the new
        # location) — needed to fix relative imports inside the tree (2.1).
        moved_map = {}
        if os.path.isdir(abs_new):
            for root, dirs, filenames in os.walk(abs_new):
                dirs[:] = [d for d in dirs
                           if d not in _SKIP_DIRS
                           or (d.casefold() == "addons" and (allow_addons or allow_self_edit))]
                for fn in filenames:
                    rel = os.path.relpath(os.path.join(root, fn), abs_new).replace("\\", "/")
                    moved_map[old_prefix + rel] = new_prefix + rel

        root_path = os.path.abspath(project_root)
        for root, dirs, files in os.walk(root_path):
            dirs[:] = [d for d in dirs
                       if d not in _SKIP_DIRS
                       or (d.casefold() == "addons" and (allow_addons or allow_self_edit))]
            for filename in files:
                ext = os.path.splitext(filename)[1].lower()
                if ext not in (".gd", ".tscn", ".tres", ".gdshader", ".gdshaderinc") and filename != "project.godot":
                    continue
                abs_file = os.path.join(root, filename)
                rel_file = os.path.relpath(abs_file, root_path).replace("\\", "/")
                godot_file = "res://" + rel_file
                if godot_file.startswith(old_prefix):
                    continue
                if not can_reference_project_path(
                        godot_file, project_root, allow_addons=allow_addons,
                        allow_self_edit=allow_self_edit, addon_dir=addon_dir):
                    continue
                try:
                    raw, text, bom = _read_file_text(abs_file)
                except Exception:
                    continue

                mod_text = text
                internal_changes = 0
                if ext == ".gd" and godot_file.startswith(new_prefix):
                    # The file itself was moved: its relative imports may point
                    # outside the tree and broke when the depth changed (2.1).
                    f_old = old_prefix + godot_file[len(new_prefix):]
                    mod_text, internal_changes = update_internal_relative_paths(
                        mod_text, f_old, godot_file, project_root,
                        moved_files_map=moved_map)
                mod_text, count1 = dir_pat.subn(new_prefix + r"\1", mod_text)
                mod_text, count2 = exact_dir_pat.subn(new_no_slash, mod_text)
                count = count1 + count2 + internal_changes
                if count > 0:
                    # Guard every touched GDScript with the linter (2.3).
                    if ext == ".gd":
                        lint_errors = gd_lint.lint_gdscript(mod_text)
                        if lint_errors:
                            print("[sync_references_after_external_move] Lint error in %s, skipping: %s"
                                  % (godot_file, lint_errors[0]))
                            continue
                    after_bytes = (b"\xef\xbb\xbf" if bom else b"") + mod_text.encode("utf-8")
                    files_to_modify.append({
                        "action": "patch_file",
                        "path": godot_file,
                        "absolute": abs_file,
                        "before_hash": _sha256(raw),
                        "before_bytes": raw,
                        "after_bytes": after_bytes,
                        "occurrences": count,
                    })
                    total_refs += count

        # Companion .import files inside the moved tree still reference the
        # old location in source_file= (2.2).
        if os.path.isdir(abs_new):
            imp_pat = re.compile(r"(\bsource_file\s*=\s*[\"'])" + re.escape(old_prefix))
            for root, dirs, filenames in os.walk(abs_new):
                dirs[:] = [d for d in dirs
                           if d not in _SKIP_DIRS
                           or (d.casefold() == "addons" and (allow_addons or allow_self_edit))]
                for fn in filenames:
                    if not fn.lower().endswith(".import"):
                        continue
                    abs_imp = os.path.join(root, fn)
                    rel_imp = os.path.relpath(abs_imp, root_path).replace("\\", "/")
                    if not can_write_project_path(
                            "res://" + rel_imp, project_root,
                            allow_addons=allow_addons,
                            allow_self_edit=allow_self_edit, addon_dir=addon_dir):
                        continue
                    try:
                        imp_raw, imp_text, imp_bom = _read_file_text(abs_imp)
                    except Exception:
                        continue
                    mod_imp_text, imp_count = imp_pat.subn(r"\g<1>" + new_prefix, imp_text)
                    if imp_count > 0:
                        files_to_modify.append({
                            "action": "patch_file",
                            "path": "res://" + rel_imp,
                            "absolute": abs_imp,
                            "before_hash": _sha256(imp_raw),
                            "before_bytes": imp_raw,
                            "after_bytes": (b"\xef\xbb\xbf" if imp_bom else b"") + mod_imp_text.encode("utf-8"),
                            "occurrences": imp_count,
                        })
                        total_refs += imp_count
    else:
        # 2. Single file
        references = find_file_references(
            project_root, old_path, allow_addons=allow_addons,
            skip_source_check=True, allow_self_edit=allow_self_edit,
            addon_dir=addon_dir)
        exact_pattern = re.compile(
            r'(?<=["\'\*])' + re.escape(old_path) + r'(?=["\'\s,\]])'
        )
        for ref in references:
            before_text = ref["text"]
            after_text = before_text

            if ref.get("rel_matches"):
                for start, end, _cand in sorted(ref["rel_matches"], key=lambda x: x[0], reverse=True):
                    after_text = after_text[:start] + new_path + after_text[end:]

            after_text = exact_pattern.sub(new_path, after_text)

            if after_text != before_text:
                if ref["path"].lower().endswith(".gd"):
                    lint_errors = gd_lint.lint_gdscript(after_text)
                    if lint_errors:
                        print("[sync_references_after_external_move] Lint error in %s, skipping: %s" % (ref["path"], lint_errors[0]))
                        continue
                after_bytes = (b"\xef\xbb\xbf" if ref["bom"] else b"") + after_text.encode("utf-8")
                files_to_modify.append({
                    "action": "patch_file",
                    "path": ref["path"],
                    "absolute": ref["absolute"],
                    "before_hash": _sha256(ref["raw"]),
                    "before_bytes": ref["raw"],
                    "after_bytes": after_bytes,
                    "occurrences": ref["occurrences"],
                })
                total_refs += ref["occurrences"]

        # The moved file itself may contain relative imports that broke when
        # its directory depth changed (2.1).
        if os.path.isfile(abs_new) and new_path.lower().endswith(".gd"):
            mv_raw, mv_text, mv_bom = _read_file_text(abs_new)
            mod_mv_text, internal_changes = update_internal_relative_paths(
                mv_text, old_path, new_path, project_root)
            if internal_changes > 0:
                lint_errors = gd_lint.lint_gdscript(mod_mv_text)
                if lint_errors:
                    print("[sync_references_after_external_move] Lint error in %s, skipping: %s"
                          % (new_path, lint_errors[0]))
                else:
                    files_to_modify.append({
                        "action": "patch_file",
                        "path": new_path,
                        "absolute": abs_new,
                        "before_hash": _sha256(mv_raw),
                        "before_bytes": mv_raw,
                        "after_bytes": (b"\xef\xbb\xbf" if mv_bom else b"") + mod_mv_text.encode("utf-8"),
                        "occurrences": internal_changes,
                    })
                    total_refs += internal_changes

        # Check companion .import
        abs_old_import = abs_old + ".import"
        abs_new_import = abs_new + ".import"
        if os.path.isfile(abs_old_import) and not os.path.exists(abs_new_import):
            imp_raw, imp_text, imp_bom = _read_file_text(abs_old_import)
            mod_imp_text = re.sub(
                r'(\bsource_file\s*=\s*["\'])' + re.escape(old_path) + r'(["\'])',
                r'\g<1>' + new_path + r'\2',
                imp_text
            )
            files_to_modify.append({
                "action": "move_file",
                "path": old_path + ".import",
                "dest": new_path + ".import",
                "absolute": abs_old_import,
                "dest_absolute": abs_new_import,
                "before_hash": _sha256(imp_raw),
                "before_bytes": imp_raw,
                "after_bytes": (b"\xef\xbb\xbf" if imp_bom else b"") + mod_imp_text.encode("utf-8") if mod_imp_text != imp_text else imp_raw,
                "occurrences": 1 if mod_imp_text != imp_text else 0,
            })
        elif os.path.isfile(abs_new_import):
            imp_raw, imp_text, imp_bom = _read_file_text(abs_new_import)
            mod_imp_text = re.sub(
                r'(\bsource_file\s*=\s*["\'])' + re.escape(old_path) + r'(["\'])',
                r'\g<1>' + new_path + r'\2',
                imp_text
            )
            if mod_imp_text != imp_text:
                files_to_modify.append({
                    "action": "patch_file",
                    "path": new_path + ".import",
                    "absolute": abs_new_import,
                    "before_hash": _sha256(imp_raw),
                    "before_bytes": imp_raw,
                    "after_bytes": (b"\xef\xbb\xbf" if imp_bom else b"") + mod_imp_text.encode("utf-8"),
                    "occurrences": 1,
                })

        # Check companion .uid
        abs_old_uid = abs_old + ".uid"
        abs_new_uid = abs_new + ".uid"
        if os.path.isfile(abs_old_uid) and not os.path.exists(abs_new_uid):
            uid_raw, _, _ = _read_file_text(abs_old_uid)
            files_to_modify.append({
                "action": "move_file",
                "path": old_path + ".uid",
                "dest": new_path + ".uid",
                "absolute": abs_old_uid,
                "dest_absolute": abs_new_uid,
                "before_hash": _sha256(uid_raw),
                "before_bytes": uid_raw,
                "after_bytes": uid_raw,
                "occurrences": 0,
            })

    # Rollback anchor: the move itself happened outside our transaction log
    # (FileSystemDock), so nothing may execute it again — but the journal needs
    # a record that lets rollback move the file/directory back (1.1).
    if os.path.lexists(abs_new):
        files_to_modify.append({
            "action": "external_move_record",
            "path": old_path,
            "dest": new_path,
            "absolute": abs_old,
            "dest_absolute": abs_new,
            "is_directory": dir_mode,
        })

    if not files_to_modify:
        return {
            "ok": True,
            "entry_id": None,
            "old_path": old_path,
            "new_path": new_path,
            "is_directory": is_directory,
            "reference_count": 0,
            "file_count": 0,
            "changed_paths": [],
        }

    prepared = {
        "files": files_to_modify,
        "old_path": old_path,
        "new_path": new_path,
        "is_directory": dir_mode,
        "reference_count": total_refs,
    }
    result = apply_prepared_file_rename(
        project_root, prepared, chat_id=chat_id, chat_title=chat_title,
        allow_addons=allow_addons, allow_self_edit=allow_self_edit,
        addon_dir=addon_dir)
    result["ok"] = True
    return result

