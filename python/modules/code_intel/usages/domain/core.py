"""modules/code_intel/usages/domain/core.py - поиск использований символа (R-11).

Перенос read-only половины эталонного `symbol_refactor_part2.find_references`:
locator объявления → места использования с координатами, типом связи и
уверенностью (`proven` / `probable` / `dynamic`), причина в `note` для
недоказанных мест. Домен не знает про диск: индекс и тексты приносит `app.py`.

`analyze_rename` (что изменится, риски, снятые места) здесь нет намеренно: это
следующий срез того же модуля (`parity.md`, строка `analyze_rename`).
"""

from python.formats import gdscript
from python.formats.gdscript.method_guards import NOTE, pairs
from python.kernel.errors import AppError
from python.modules.code_intel.shared import bound_names, symbol_index

from python.modules.code_intel.shared.symbol_query import (
    build_query, declaration_kind, locate, validate_symbol,
)

from .mixed import API_KINDS, arguments, attach as attach_cs, cross_references, place as usage_place

from .evidence import (owner_shadows_name, reference_in_other_scope,
                       reference_is_safe, super_method, token_neighbors, unverified_reason)

#: Стратегии подготовки. Присвоенная месту уверенность от них не зависит.
MODES = ("strict", "probable")

#: Перед какими API строка с именем символа — реальная ссылка, а не текст.
#: Вывод из сигнатур Godot, а не догадка; `print("Player")` сюда не входит.
DYNAMIC_STRING_CALLS = {
    "instantiate": "ClassDB.instantiate",
    "set": "set() по имени",
    "get": "get() по имени",
    "has_signal": "has_signal()",
    "has_method": "has_method()",
    "emit_signal": "emit_signal()",
    "is_connected": "is_connected()",
    "call": "call() по имени",
    "call_deferred": "call_deferred() по имени",
    "connect": "connect() по имени",
    "disconnect": "disconnect() по имени",
    "get_signal": "get_signal()",
    "tr": "tr() по имени",
    "translate": "translate() по имени",
    "to_upper": "to_upper()",
    "to_lower": "to_lower()",
    "capitalize": "capitalize()",
}


def build_rename_query(kind, old_name, new_name, declaration, mode=None,
                       allow_unverified=None):
    """Запрос `analyze_rename`: тот же поиск плюс обязательное новое имя (R-15).

    `allow_unverified` расширяет список затрагиваемых путей вероятными ссылками;
    строгий отказ из-за динамических строк проверяет компилятор плана.
    """
    if not str(new_name or "").strip():
        raise AppError("invalid_input",
                       "new_name обязателен: analyze_rename отвечает на вопрос "
                       "«что изменится при переименовании»",
                       hint="Укажи новое имя символа — допустимый идентификатор GDScript")
    mode_text = str(mode or "strict").strip()
    if mode_text not in MODES:
        raise AppError("invalid_input",
                       "mode должен быть одним из: %s" % ", ".join(MODES),
                       hint="strict — консервативно; probable эталон применяет "
                            "только при подготовке переименования")
    if allow_unverified is None:
        allow_unverified = False
    if not isinstance(allow_unverified, bool):
        raise AppError("invalid_input",
                       "allow_unverified должен быть true или false, получено: %r"
                       % (allow_unverified,))
    query = build_query(kind, old_name, new_name, declaration)
    query.mode = mode_text
    query.allow_unverified = allow_unverified
    return query


def exact_string_value(raw):
    """Значение строкового литерала без кавычек (одинарных и тройных)."""
    if len(raw) < 2:
        return ""
    width = 3 if raw[:3] in ('"""', "'''") else 1
    return raw[width:-width] if len(raw) >= width * 2 else ""


def _strings(tokens, path, query, bound):
    """Only the name argument of a call; an already resolved constructor is a single proven hit."""
    guards = {t['start'] for t, _ in pairs(tokens, query.old_name)} if query.kind == 'function' else set()
    code = [t for t in tokens if t['kind'] != 'newline']
    _, literals = arguments(code)
    for i, api in literals.items():
        token = code[i]
        if not token['closed'] or exact_string_value(token['value']) != query.old_name:
            continue
        if (path, token['line'], token['column']+1) in bound:
            continue
        if api.lower() in API_KINDS.get(query.kind, ()):
            reason = DYNAMIC_STRING_CALLS.get(api, api + '() по имени')
        elif api in DYNAMIC_STRING_CALLS and not any(api in group for group in API_KINDS.values()):
            reason = DYNAMIC_STRING_CALLS[api]
        else:
            continue
        yield usage_place(path, token, 'string', NOTE if token['start'] in guards else reason, True)


def require_source(index, path):
    failed = index.get('cs_failed', {})
    if path in failed or (path is None and failed):
        reason = failed.get(path) or ('unavailable' if 'unavailable' in failed.values() else 'invalid_input')
        raise AppError(reason, 'Разбор C# недоступен.' if reason=='unavailable' else 'В области поиска есть неполный код C#.',
                       hint='Уточните declaration или declaration_path. Для проверки текста используйте search и read.')


def _gd_places(index, query, target_entry, declaration):
    declarations = [item for entry in index["files"] for item in entry["declarations"]]
    target_class = symbol_index.class_name_for(target_entry)
    subclass_paths = symbol_index.subclasses(index, query.path, target_class)
    all_target_classes = {target_class} if target_class else set()
    for sub_path in subclass_paths:
        sub_entry = symbol_index.entry_for(index, sub_path)
        if sub_entry:
            sub_class = symbol_index.class_name_for(sub_entry)
            if sub_class:
                all_target_classes.add(sub_class)
    usages = []
    if query.kind in ('function', 'signal') and declaration['owner'] == 'script':
        owners = bound_names.script_owners(index, declaration)
        for path, text in bound_names.sources(index, owners):
            usages.extend(dict(path=path, line=l, column=c, link=link, confidence='proven', note=None)
                          for l, c, link in bound_names.places(path, text, query.kind, query.old_name, owners))
    bound = {(p['path'], p['line'], p['column']) for p in usages}
    resolve_super = (super_method(index, query.old_name) if query.kind == "function"
                     and declaration["owner"] == "script" else None)
    for entry in index["files"]:
        independent_member = (
            query.kind in ("function", "signal")
            and declaration.get("owner") == "script"
            and entry["path"] != query.path
            and entry["path"] not in subclass_paths
            and any(item.get("owner") == "script" and item.get("kind") == query.kind
                    and item.get("name") == query.old_name
                    for item in entry["declarations"]))
        tokens = gdscript.tokenize(entry["text"])
        typed = _typed(entry)
        for fact in entry["references"]:
            if fact.get("name") != query.old_name:
                continue
            if independent_member:
                ref_i = next((i for i, token in enumerate(tokens)
                              if token['start'] == fact.get('start')), None)
                self_call = (fact.get('context') == 'member' and ref_i is not None
                             and ref_i >= 2 and tokens[ref_i - 2]['value'] == 'self')
                if fact.get('context') in ('call', 'identifier') or self_call:
                    continue
            if reference_in_other_scope(fact, declaration, query.kind, declarations):
                continue
            # Локальная тень — доказанно ДРУГАЯ сущность: место исключается.
            if (query.kind in ("variable", "const", "enum", "enum_member",
                               "class_name")
                    and fact.get("context") != "member"
                    and owner_shadows_name(fact.get("owner"), fact.get("name"),
                                           entry["declarations"])):
                continue
            parent_method = resolve_super(entry, fact, tokens) if resolve_super else None
            if parent_method is not None and parent_method != declaration:
                continue
            safe = parent_method is not None or reference_is_safe(
                query.kind, fact, tokens, query.path, entry["path"], target_class,
                declarations, subclass_paths, all_target_classes,
                declaration.get("owner"), typed)
            usages.append({
                "path": entry["path"], "line": fact.get("line"),
                "column": fact.get("column") or 1,
                "link": fact.get("context") or "identifier",
                "confidence": "proven" if safe else "probable",
                "note": None if safe else (
                    unverified_reason(
                        query.kind, fact, tokens, query.path, entry["path"],
                        target_class, declarations, subclass_paths,
                        all_target_classes, declaration.get("owner"), typed)
                    or "не доказано: связь с символом не установлена")})
        if entry['strings']:
            usages.extend(_strings(tokens, entry['path'], query, bound))
    return usages


def find(index, query, *, with_context=False):
    """Места использования символа: список, счётчики и эхо запроса."""
    require_source(index, query.path)
    declaration = locate(symbol_index.declarations(index), query)
    csharp = 'node' in declaration
    entries = index['csharp'] if csharp else index['files']
    target_entry = next(entry for entry in entries if entry['path']==query.path)
    usages = [usage_place(query.path, declaration, 'declaration')]
    if not csharp:
        usages.extend(_gd_places(index, query, target_entry, declaration))
    if index.get('csharp'):
        usages.extend(cross_references(index, declaration))
    usages.sort(key=lambda item: (item["path"], item["line"], item["column"]))
    by_link = {}
    for place in usages:
        by_link[place["link"]] = by_link.get(place["link"], 0) + 1
    result = {"kind": query.kind, "old_name": query.old_name,
            "new_name": query.new_name, "declaration": query.declaration,
            "usages": usages, "by_link": by_link,
            "proven_count": sum(1 for item in usages if item["confidence"] == "proven"),
            "probable_count": sum(1 for item in usages if item["confidence"] == "probable"),
             "dynamic_count": sum(1 for item in usages if item["confidence"] == "dynamic")}
    if index.get('cs_failed') or index.get('unreadable'):
        result['incomplete'] = True
    if with_context and csharp:
        return attach_cs(result, target_entry, declaration)
    if with_context:
        from .function_context import attach
        return attach(result, target_entry, declaration)
    return result


def analyze(index, query):
    """Предпросмотр переименования: тот же поиск, другой отчёт (part2:685-718).

    Второго обхода файлов нет: `find` уже дал места с доказательствами, здесь
    только группировка — затронутые файлы с учётом allow_unverified
    и риски строками. Формат строки эталонный: его
    читают человек и модель, поэтому в объекты он не превращается.
    """
    if index.get('unreadable'):
        raise AppError('invalid_input', 'Неполный анализ: не удалось прочитать часть видимых скриптов или сцен.',
                       hint='Проверьте доступность и размер файлов, затем повторите анализ перед переименованием.')
    if index.get('cs_failed'):
        reason = 'unavailable' if 'unavailable' in index['cs_failed'].values() else 'invalid_input'
        raise AppError(reason, 'Неполный анализ C#: нельзя безопасно подготовить переименование.',
                       hint='Проверьте поддержку C# и полноту разрешённых исходников, затем повторите план.')
    result = find(index, query)
    usages = result["usages"]
    return {
        "kind": query.kind, "old_name": query.old_name,
        "new_name": query.new_name, "declaration": query.declaration,
        "allow_unverified": bool(query.allow_unverified),
        "mode": query.mode or "strict",
        "usages": usages,
        "affected_paths": sorted({item["path"] for item in usages
                                   if not item["path"].lower().endswith('.cs') and
                                   (item["confidence"] == "proven" or
                                    (item["confidence"] == "probable" and query.allow_unverified))}),
        "risks": [risk_line(item) for item in usages
                  if item["confidence"] != "proven"],
        "by_link": result["by_link"],
        "proven_count": result["proven_count"],
        "probable_count": result["probable_count"],
        "dynamic_count": result["dynamic_count"],
        "declaration_path": query.path,
        "declaration_line": query.line,
    }


def risk_line(place):
    """Строка риска в формате эталона: `path:line [link, confidence] — note`."""
    note = place.get("note")
    return "%s:%s [%s, %s]%s" % (place["path"], place["line"], place["link"],
                                 place["confidence"],
                                 (" — " + note) if note else "")


def _typed(entry):
    """Явные типы ресиверов из объявлений файла (инференс не угадывается).

    Парсер не заполняет `type`, поэтому словарь пуст — ровно как у эталона:
    доказательства через аннотации ресивера здесь не срабатывают, и это не
    регресс переноса, а перенос поведения как есть.
    """
    return {item.get("name"): item.get("type") for item in entry["declarations"]
            if item.get("type")}

