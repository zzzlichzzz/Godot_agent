# -*- coding: utf-8 -*-

"""symbol_refactor_part3 — часть symbol_refactor.py (вынесено split_refactor).

Фасад и точка входа — symbol_refactor.py: он реэкспортирует имена модуля.
"""

from dataclasses import dataclass
import os
import re
import tempfile
import gd_api_check
import gd_lint
import gd_semantic_parser
import history_manager
from minilich import ml_project_index
from project_tools import (_resolve_safe_path, build_diff_preview,
                           can_write_project_path)

from symbol_refactor_data import _DECL_KINDS

from symbol_refactor_part1 import (LocatorError,
    RenameError,
    StaleRenameError,
    UnsafeRenameError,
    UnsupportedRenameError,
    _class_name_for_file,
    _collect_path_reference_edits,
    _collect_scene_connection_edits,
    _collect_scene_property_edits,
    _decl_kind,
    _exact_string_value,
    _find_subclasses,
    _move_with_uid,
    _owner_belongs_to_script,
    _owner_is_script_scope,
    _owner_is_top_level,
    _owner_shadows_name,
    _owner_within,
    _plan_file_rename,
    _project_lock,
    _read_source,
    _reference_in_other_scope,
    _replace_file,
    _sha256,
    _typed_receivers,
    _unverified_reason,
    _validate_action)

from symbol_refactor_part2 import (_add_allowed_addon_semantics,
    _assert_hierarchy_renamed,
    _classify_string_reference_kind,
    _collision,
    _engine_class_name,
    _excluded_places,
    _is_real_conflict,
    _project_global_names,
    _reference_is_safe,
    _unwritable_subclass_overrides,
    _usage_excluded)


def _locate_declaration(snapshot, target_path, kind, old_name, line, column):
    declarations = []
    for entry in snapshot["files"]:
        path = "res://" + entry["path"]
        for item in entry["semantic"].get("declarations", []):
            declarations.append(dict(item, path=path, sha256=entry.get("sha256")))
    candidates = [item for item in declarations
                  if item.get("path") == target_path and item.get("line") == line
                  and item.get("kind") == _decl_kind(kind)
                  and item.get("name") == old_name
                  and (column is None or item.get("column") == column)]
    if len(candidates) != 1:
        available = sorted({item.get("name") for item in declarations
                            if item.get("path") == target_path
                            and item.get("kind") in _DECL_KINDS
                            and item.get("name")})
        raise LocatorError(
            "В %s:%d нет объявления вида %s с именем %s. Объявления этого "
            "скрипта: %s. Возьми точную строку объявления из gather_context "
            "или read_function."
            % (target_path, line, kind, old_name,
               ", ".join(available[:12]) or "нет"))
    declaration = candidates[0]
    return declarations, declaration


def _check_owner(kind, declaration, declarations):
    if kind in ("function", "signal") and declaration.get("owner") != "script":
        if not _owner_is_top_level(declaration.get("owner"), declarations):
            raise UnsupportedRenameError(
                "Члены вложенных классов переименовываются только для классов "
                "верхнего уровня скрипта")
    if kind == "variable" and declaration.get("owner") != "script":
        if not _owner_belongs_to_script(declaration.get("owner"), declarations):
            raise UnsupportedRenameError(
                "Локальные переменные переименовываются только внутри функций "
                "верхнего уровня скрипта")
    if kind in ("const", "enum") and declaration.get("owner") != "script":
        raise UnsupportedRenameError("Константы и enum переименовываются только на верхнем уровне скрипта")
    if kind == "enum_member" and not _owner_is_top_level(
            declaration.get("owner"), declarations):
        raise UnsupportedRenameError("Members enum переименовываются только в enum верхнего уровня")
    target_enum_name = None
    if kind == "enum_member" and declaration.get("owner") != "script":
        target_enum_name = next(
            (item.get("name") for item in declarations
             if item.get("id") == declaration.get("owner")), None)
    return target_enum_name


def _target_hierarchy(project_root, snapshot, target_path, kind, old_name):
    target_entry = next(entry for entry in snapshot["files"]
                        if "res://" + entry["path"] == target_path)
    target_class = _class_name_for_file(target_entry["semantic"])
    all_target_classes = {target_class} if target_class else set()
    subclasses = _find_subclasses(project_root, target_path, target_class, snapshot)
    if kind in ("function", "signal", "variable", "class_name", "const", "enum"):
        for sc in subclasses:
            sc_entry = next((e for e in snapshot["files"] if "res://" + e["path"] == sc), None)
            if sc_entry:
                sc_cls = _class_name_for_file(sc_entry["semantic"])
                if sc_cls:
                    all_target_classes.add(sc_cls)

    for sc in sorted(subclasses):
        sc_entry = next((e for e in snapshot["files"] if "res://" + e["path"] == sc), None)
        if not sc_entry:
            continue
        for item in sc_entry["semantic"].get("declarations", []):
            if (item.get("owner") == "script" and item.get("name") == old_name
                    and item.get("kind") != kind):
                raise RenameError(
                    "В подклассе %s есть собственное объявление %s (%s), перекрывающее "
                    "переименовываемое; переименование остановлено"
                    % (sc, old_name, item.get("kind")))
    return target_class, subclasses, all_target_classes


def _check_global_names(project_root, new_name, addon_dir):
    if _engine_class_name(project_root, new_name, addon_dir=addon_dir):
        raise UnsafeRenameError("Новое имя %s занято классом движка Godot" % new_name)
    autoloads, input_actions = _project_global_names(project_root)
    if new_name in autoloads:
        raise UnsafeRenameError("Новое имя %s совпадает с autoload этого проекта"
                          % new_name)
    if new_name in input_actions:
        raise UnsafeRenameError("Новое имя %s совпадает с действием ввода InputMap"
                          % new_name)


def _check_partial_sources(project_root, snapshot, target_path, subclasses, old_name, warnings):
    # A partial parse outside the hierarchy is tolerable only if it cannot hide a use.
    partial_paths = ["res://" + entry["path"] for entry in snapshot["files"]
                     if entry["semantic"].get("parse_status") != "ok"]
    if partial_paths:
        hierarchy_now = {target_path} | subclasses
        blocking = [path for path in partial_paths if path in hierarchy_now]
        mentioning = []
        for path in partial_paths:
            if path in blocking:
                continue
            try:
                _abs, _raw, source, _bom = _read_source(project_root, path)
            except Exception:
                mentioning.append(path)
                continue
            if re.search(r"\b%s\b" % re.escape(old_name), source):
                mentioning.append(path)
        if blocking:
            raise RenameError(
                "Не удалось разобрать файл в иерархии символа: %s; неизвестно, "
                "что в нём нужно переименовать. Переименование остановлено"
                % ", ".join(sorted(blocking)[:4]))
        if mentioning:
            raise RenameError(
                "Не удалось разобрать файл, где встречается %s: %s; неизвестно, "
                "все ли вхождения найдены. Переименование остановлено"
                % (old_name, ", ".join(sorted(mentioning)[:4])))
        warnings.append(
            "Не удалось полностью разобрать %d файл(ов) вне иерархии и без "
            "упоминания %s (%s); на это переименование они не влияют, но эти "
            "файлы остались непроверенными"
            % (len(partial_paths), old_name, ", ".join(sorted(partial_paths)[:4])))


def _check_conflicts(target, new_name, warnings, collided):
    declaration, declarations = target.declaration, target.declarations
    kind, old_name, target_path = target.kind, target.old_name, target.path
    subclasses = target.subclasses
    if collided and _is_real_conflict(collided, declaration, kind, subclasses):
        raise UnsafeRenameError("Новое имя уже объявлено в том же пространстве: %s:%s"
                          % (collided.get("path"), collided.get("line")))
    if collided:
        warnings.append(
            "В %s:%s уже есть объявление %s (%s) — имена совпадают, но это "
            "локальное имя чужого скрипта, переименование его не ломает"
            % (collided.get("path"), collided.get("line"), new_name,
               collided.get("kind")))
    if kind == "class_name":
        duplicates = [item for item in declarations
                      if item.get("kind") == kind and item.get("name") == old_name]
        if len(duplicates) != 1:
            raise LocatorError("class_name неоднозначен: найдено объявлений %d" % len(duplicates))
    else:
        duplicates = [item for item in declarations
                      if item.get("path") == target_path
                      and item.get("kind") == _decl_kind(kind)
                      and item.get("name") == old_name
                      and (kind != "enum_member"
                           or item.get("owner") == declaration.get("owner"))
                      and (declaration.get("owner") == "script"
                           or item.get("owner") == declaration.get("owner"))]
        if len(duplicates) != 1:
            raise LocatorError("Имя неоднозначно внутри скрипта: найдено объявлений %d" % len(duplicates))


@dataclass(frozen=True)
class _RenameTarget:
    path: str
    kind: str
    old_name: str
    declaration: dict
    declarations: list
    subclasses: set
    target_class: str | None
    all_target_classes: set
    target_enum_name: str | None


def _resolve_target(project_root, snapshot, target_path, kind, old_name, new_name, line, column, addon_dir):
    declarations, declaration = _locate_declaration(snapshot, target_path, kind, old_name, line, column)
    enum_name = _check_owner(kind, declaration, declarations)
    target_class, subclasses, classes = _target_hierarchy(project_root, snapshot, target_path, kind, old_name)
    target = _RenameTarget(target_path, kind, old_name, declaration, declarations,
                           subclasses, target_class, classes, enum_name)
    _check_global_names(project_root, new_name, addon_dir)
    collided = _collision(declarations, declaration, kind, new_name, subclasses=subclasses)
    warnings = []
    _check_partial_sources(project_root, snapshot, target_path, subclasses, old_name, warnings)
    _check_conflicts(target, new_name, warnings, collided)
    return target, warnings


def _declaration_edits(target, snapshot, excluded):
    declaration, target_path = target.declaration, target.path
    kind, old_name, subclasses = target.kind, target.old_name, target.subclasses
    if _usage_excluded(excluded, target_path, declaration.get("line")):
        raise RenameError(
            "Место объявления %s:%s снято пользователем: переименование "
            "невозможно — использования остались бы со старым именем. "
            "Снимите галочки с мест использования, а не с объявления"
            % (target_path, declaration.get("line")))
    edits_by_path = {target_path: [(declaration["start"], declaration["end"])]}
    for sc in sorted(subclasses):
        sc_entry = next((e for e in snapshot["files"] if "res://" + e["path"] == sc), None)
        if not sc_entry:
            continue
        for item in sc_entry["semantic"].get("declarations", []):
            if (item.get("kind") == _decl_kind(kind) and item.get("name") == old_name
                    and item.get("owner") == "script"):
                edits_by_path.setdefault(sc, []).append((item["start"], item["end"]))
    return edits_by_path


class _ReferenceScan:
    """Mutable evidence for one preview, shared across files in snapshot order."""

    def __init__(self, target, snapshot, excluded, allow_unverified):
        self.target = target
        self.excluded = excluded
        self.allow_unverified = allow_unverified
        self.edits_by_path = _declaration_edits(target, snapshot, excluded)
        self.ambiguities = []
        self.dynamic_references = []
        self.skipped_usages = []
        self.reference_edits = 0
        self.proven_spans = {(path, start, end) for path, spans in self.edits_by_path.items()
                             for start, end in spans}

    def scan(self, project_root, snapshot, policy):
        for entry in snapshot["files"]:
            path = "res://" + entry["path"]
            if not can_write_project_path(path, project_root, **policy):
                continue
            _absolute, raw, text, _bom = _read_source(project_root, path)
            if entry.get("sha256") != _sha256(raw):
                raise StaleRenameError("Семантический индекс устарел для %s" % path)
            tokens = gd_semantic_parser.tokenize(text)
            self._references(path, entry, text, tokens)
            self._strings(path, entry, text, tokens)

    def _references(self, path, entry, text, tokens):
        target = self.target
        kind, old_name, target_path = target.kind, target.old_name, target.path
        declaration, declarations = target.declaration, target.declarations
        target_class, subclasses = target.target_class, target.subclasses
        all_target_classes, target_enum_name = target.all_target_classes, target.target_enum_name
        typed = _typed_receivers(text)
        for fact in entry["semantic"].get("references", []):
            if fact.get("name") != old_name:
                continue
            if (declaration.get("owner") == "script" and path != target_path
                    and path not in subclasses
                    and any(item.get("owner") == "script"
                            and item.get("kind") == kind
                            and item.get("name") == old_name
                            for item in entry["semantic"].get("declarations", []))):
                ref_i = next((i for i, token in enumerate(tokens)
                              if token.get("start") == fact.get("start")), None)
                self_call = (fact.get("context") == "member" and ref_i is not None
                             and ref_i >= 2 and tokens[ref_i - 2].get("value") == "self")
                if fact.get("context") in ("call", "identifier") or self_call:
                    continue
            if _usage_excluded(self.excluded, path, fact.get("line")):
                self.skipped_usages.append(
                    "%s:%s:%s — снято пользователем, имя не переименовано"
                    % (path, fact.get("line"), fact.get("column")))
                continue
            if _reference_is_safe(kind, fact, text, tokens, target_path, path,
                                  target_class, typed,
                                  entry["semantic"].get("declarations", []),
                                  bool(declaration.get("static")),
                                  subclasses=subclasses,
                                  all_target_classes=all_target_classes,
                                  target_enum_name=target_enum_name,
                                  root_owner=declaration.get("owner"),
                                  root_declarations=declarations):
                self.edits_by_path.setdefault(path, []).append((fact["start"], fact["end"]))
                self.proven_spans.add((path, fact["start"], fact["end"]))
                self.reference_edits += 1
            elif (declaration.get("owner") != "script" and kind in ("function", "signal")
                  and not _owner_within(fact.get("owner"), declaration.get("owner"),
                                         declarations)):
                continue
            elif _reference_in_other_scope(fact, declaration, kind, declarations):
                continue
            elif (kind in ("variable", "const", "enum", "enum_member", "class_name")
                  and fact.get("context") != "member"
                  and _owner_shadows_name(
                      fact.get("owner"), fact.get("name"),
                      entry["semantic"].get("declarations", []))):
                continue
            else:
                if (path, fact["start"], fact["end"]) in self.proven_spans:
                    continue  # Another fact already proved and scheduled this exact edit.
                if self.allow_unverified:
                    self.edits_by_path.setdefault(path, []).append(
                        (fact["start"], fact["end"]))
                    self.reference_edits += 1
                    reason = _unverified_reason(
                        kind, fact, text, tokens, target_path, path,
                        target_class, typed,
                        entry["semantic"].get("declarations", []),
                        subclasses, all_target_classes,
                        declaration.get("owner"), suggest_annotation=False)
                    self.ambiguities.append(
                        {"path": path, "line": fact.get("line"),
                         "column": fact.get("column"), "reason": reason, "included": True})
                else:
                    self.ambiguities.append(
                        {"path": path, "line": fact.get("line"),
                         "column": fact.get("column"), "included": False,
                         "reason": "ссылка не доказана, имя не переименовано"})

    def _strings(self, path, entry, text, tokens):
        kind, old_name = self.target.kind, self.target.old_name
        for fact in entry["semantic"].get("strings", []):
            if _exact_string_value(str(fact.get("value") or "")) != old_name:
                continue
            reason_kind, reason = _classify_string_reference_kind(
                text, tokens, fact.get("start"), fact.get("end"))
            if not reason:
                continue
            if reason_kind == "class" and kind == "class_name":
                raw = str(fact.get("value") or "")
                # Only edit a plain quoted class name with an exact source span.
                start, end = fact["start"] + 1, fact["end"] - 1
                if (len(raw) >= 2 and raw[0] in "\"'" and raw[-1] == raw[0]
                        and text[start:end] == old_name):
                    self.edits_by_path.setdefault(path, []).append((start, end))
                    self.reference_edits += 1
                    self.proven_spans.add((path, start, end))
                    continue
            self.dynamic_references.append(
                "%s:%s — %s(\"%s\"); проверьте вручную"
                % (path, fact.get("line"), reason, old_name))

    def validate(self, mode):
        declaration, target_path = self.target.declaration, self.target.path
        unverified_references = [
            "%s:%s:%s — %s" % (item["path"], item["line"], item["column"],
                               item["reason"])
            for item in self.ambiguities]
        declaration_edited = (declaration["start"], declaration["end"]) in (
            self.edits_by_path.get(target_path) or [])
        if declaration_edited and self.reference_edits == 0 and self.skipped_usages:
            raise RenameError(
                "Все ссылки сняты пользователем, объявление переименовывать нельзя: %s"
                % "; ".join(self.skipped_usages))
        if self.ambiguities and mode == "strict" and not self.allow_unverified:
            raise UnsafeRenameError(
                "Есть недоказанные ссылки (%d); переименование остановлено. "
                "Включи настройку «переименовывать недоказанные ссылки» или "
                "исправь их вручную: %s"
                % (len(self.ambiguities),
                   ", ".join(unverified_references[:6])))
        if self.dynamic_references and mode == "strict":
            first = self.dynamic_references[0]
            raise UnsafeRenameError(
                "Найдена динамическая ссылка по строке, её нельзя переименовать "
                "автоматически: %s. Таких мест: %d. Правь вручную либо повтори с "
                "mode=probable, приняв риск (проверь список мест перед записью)."
                % (first, len(self.dynamic_references)))
        return unverified_references


def _check_hierarchy_edits(project_root, target, snapshot, edits_by_path, new_name, policy):
    kind, old_name, target_path = target.kind, target.old_name, target.path
    declaration, declarations = target.declaration, target.declarations
    target_class, subclasses = target.target_class, target.subclasses
    _assert_hierarchy_renamed(
        kind, old_name, new_name, {target_path} | subclasses,
        {(path, start, end) for path, spans in edits_by_path.items()
         for start, end in spans}, declarations,
        owner=declaration.get("owner"))
    blocked = _unwritable_subclass_overrides(
        project_root, target_path, target_class, snapshot, kind, old_name,
        **policy)
    if blocked:
        raise RenameError(
            "Вне зоны записи есть подкласс с переопределением %s: %s:%s; "
            "переименование остановлено"
            % (old_name, blocked[0][0], blocked[0][1]))


def _script_patches(project_root, edits_by_path, old_name, new_name, addon_dir):
    files = []
    for path in sorted(edits_by_path):
        absolute, raw, before, bom = _read_source(project_root, path)
        ranges = sorted(set(edits_by_path[path]), reverse=True)
        after = before
        for start, end in ranges:
            if after[start:end] != old_name:
                raise StaleRenameError("Диапазон символа устарел для %s" % path)
            after = after[:start] + new_name + after[end:]
        problems = gd_lint.lint_gdscript(after)
        if problems:
            raise RenameError("После переименования %s не проходит gd_lint: %s"
                              % (path, problems[0]))
        before_api = set(gd_api_check.check_api_usage(project_root, before, path, addon_dir))
        after_api = set(gd_api_check.check_api_usage(project_root, after, path, addon_dir))
        introduced = sorted(after_api - before_api)
        if introduced:
            raise RenameError("После переименования %s появилась ошибка API: %s"
                              % (path, introduced[0]))
        encoded = ((b"\xef\xbb\xbf" if bom else b"") + after.encode("utf-8"))
        diff = build_diff_preview(before, after)
        diff["path"] = path
        diff["action"] = "rename_symbol"
        files.append({"path": path, "absolute": absolute,
                      "before_hash": _sha256(raw), "before_bytes": raw,
                      "after_bytes": encoded, "diff": diff,
                      "occurrences": len(ranges)})
    return files


def _scene_patches(project_root, target, new_name, policy):
    paths = {target.path} | target.subclasses
    edits = []
    if target.kind == "variable" and target.declaration.get("owner") == "script":
        edits.extend(_collect_scene_property_edits(project_root, paths, target.old_name, new_name, **policy))
    if _owner_is_script_scope(target.declaration, target.declarations):
        edits.extend(_collect_scene_connection_edits(
            project_root, paths, target.kind, target.old_name, new_name, **policy))
    return edits


def prepare_rename(project_root, action, allow_addons=False, addon_dir=None,
                   allow_self_edit=False):
    """Build a private all-file transaction without writing project files."""
    kind, old_name, new_name, target_path, line, column, mode, rename_file, allow_unverified = _validate_action(action)
    if not can_write_project_path(
            target_path, project_root, allow_addons=allow_addons,
            allow_self_edit=allow_self_edit, addon_dir=addon_dir):
        raise RenameError("Путь защищён текущей политикой доступа")
    _resolve_safe_path(project_root, target_path)

    snapshot = _add_allowed_addon_semantics(
        ml_project_index.semantic_snapshot(project_root, refresh=True),
        project_root, allow_addons, allow_self_edit, addon_dir)
    if not snapshot.get("complete"):
        raise RenameError("Семантический индекс неполон; безопасное переименование невозможно")
    policy = dict(allow_addons=allow_addons, allow_self_edit=allow_self_edit, addon_dir=addon_dir)
    target, warnings = _resolve_target(
        project_root, snapshot, target_path, kind, old_name, new_name, line, column, addon_dir)
    scan = _ReferenceScan(target, snapshot, _excluded_places(action.get("exclude") or ()), allow_unverified)
    scan.scan(project_root, snapshot, policy)
    unverified_references = scan.validate(mode)
    _check_hierarchy_edits(project_root, target, snapshot, scan.edits_by_path, new_name, policy)

    files = _script_patches(project_root, scan.edits_by_path, old_name, new_name, addon_dir)
    files.extend(_scene_patches(project_root, target, new_name, policy))
    file_rename = _plan_file_rename(project_root, target_path, new_name, addon_dir) if rename_file else None
    if file_rename:
        files.extend(_collect_path_reference_edits(project_root, file_rename, **policy))
        diff = {"path": file_rename["from"], "action": "rename_symbol",
                "dest": file_rename["to"],
                "lines": [{"type": "info",
                           "text": "Файл переименован в %s (вместе с .uid)"
                                   % file_rename["to"]}]}
    return {
        "kind": kind, "old_name": old_name, "new_name": new_name,
        "declaration": action.get("declaration"), "files": files,
        "file_rename": file_rename,
        "file_rename_diff": diff if file_rename else None,
        "dynamic_references": scan.dynamic_references,
        "warnings": warnings,
        "unverified_references": unverified_references,
        "unverified_details": [(note, item["included"]) for note, item in zip(unverified_references, scan.ambiguities)],
        "unverified_count": len(unverified_references),
        "renamed_count": _count_renamed(files, target_path,
                                         target.declaration.get("start")),
        "skipped_usages": scan.skipped_usages,
        "mode": mode,
        "allow_unverified": allow_unverified,
        "reference_count": sum(item["occurrences"] for item in files) - 1,
    }


def _count_renamed(files, target_path, declaration_start):
    """Сколько мест переименовано на самом деле.

    occurrences у файла — число ПРАВОК в нём, и объявление символа тоже
    является правкой. Значит «сколько мест изменено» — это просто сумма
    правок, без вычитания единицы: прежний reference_count вычитал единицу
    один раз на весь план, из-за чего занижался на (файлы − 1) и вводил в
    заблуждение о масштабе правки. Здесь считаем факт: и доказанные, и
    переименованные без доказательства места.
    """
    return sum(int(item.get("occurrences") or 0) for item in files)

def apply_prepared_rename(project_root, prepared, chat_id=None, chat_title=None):
    """Apply all files or restore every replaced file on a caught failure."""
    files = prepared.get("files") or []
    if not files:
        raise UnsafeRenameError("Подготовленная транзакция не содержит файлов")
    with _project_lock(project_root):
        for item in files:
            with open(item["absolute"], "rb") as handle:
                if _sha256(handle.read()) != item["before_hash"]:
                    raise StaleRenameError("Файл изменился после предпросмотра: %s" % item["path"])
        # Новый путь файла тоже попадает в журнал: на момент записи его ещё
        # нет, поэтому откат удалит его, а старый путь восстановит из
        # снапшота. Вместе это даёт возврат и содержимого, и имени файла.
        file_rename = prepared.get("file_rename")
        history_paths = [item["path"] for item in files]
        states = None
        if file_rename:
            # Новый путь и новый .uid в журнале НЕ существуют на момент
            # записи (before_present = False) — откат их удалит. Старые пути
            # восстановятся из снапшотов. Вместе это возвращает и содержимое,
            # и имя файла, и .uid одной кнопкой отката.
            history_paths.append(file_rename["to"])
            states = [{"path": file_rename["to"], "before_bytes": None,
                       "after_bytes": b""}]
            source_uid = _resolve_safe_path(project_root, file_rename["from"]) + ".uid"
            if os.path.isfile(source_uid):
                with open(source_uid, "rb") as handle:
                    uid_bytes = handle.read()
                history_paths.append(file_rename["from"] + ".uid")
                history_paths.append(file_rename["to"] + ".uid")
                states.append({"path": file_rename["from"] + ".uid",
                               "before_bytes": uid_bytes,
                               "after_bytes": uid_bytes})
                states.append({"path": file_rename["to"] + ".uid",
                               "before_bytes": None, "after_bytes": b""})
        entry_id = history_manager.record_batch_change(
            project_root, "rename_symbol", history_paths,
            chat_id=chat_id, chat_title=chat_title, states=states)
        replaced = []
        temps = []
        moved = []
        try:
            for item in files:
                directory = os.path.dirname(item["absolute"])
                descriptor, temp_path = tempfile.mkstemp(prefix=".agent_rename_", dir=directory)
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(item["after_bytes"])
                    handle.flush()
                    os.fsync(handle.fileno())
                temps.append(temp_path)
                item["temp_path"] = temp_path
            for item in files:
                _replace_file(item["temp_path"], item["absolute"])
                replaced.append(item)
            if file_rename:
                _move_with_uid(project_root, file_rename, moved)
            history_manager.commit_change(project_root, entry_id)
        except Exception:
            # Откат в обратном порядке: сначала возвращаем перенесённые файлы
            # на старые места, затем — прежнее содержимое.
            for entry in reversed(moved):
                try:
                    _replace_file(entry["dest_absolute"], entry["source_absolute"])
                    if entry.get("dest_uid") and os.path.isfile(entry["dest_uid"]):
                        _replace_file(entry["dest_uid"], entry["source_uid"])
                except OSError:
                    pass
            for item in reversed(replaced):
                with open(item["absolute"], "wb") as handle:
                    handle.write(item["before_bytes"])
            history_manager.abort_change(project_root, entry_id)
            raise
        finally:
            for temp_path in temps:
                try:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                except OSError:
                    pass
        paths = [item["path"] for item in files]
        if file_rename:
            # Старый путь исчез, новый появился: индекс обновляем по обоим.
            paths = [file_rename["to"] if path == file_rename["from"] else path
                     for path in paths]
        ml_project_index.update_entries(project_root, changed_rels=paths)
        return {"entry_id": entry_id, "changed_paths": paths,
                "file_count": len(paths), "reference_count": prepared["reference_count"]}
