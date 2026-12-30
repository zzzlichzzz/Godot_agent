"""Pure symbol validation and declaration lookup shared with rename adapters."""
import re

from python.kernel.errors import AppError

KINDS = ("class_name", "function", "signal", "variable", "const", "enum",
         "enum_member")

KEYWORDS = {
    "and", "as", "assert", "await", "break", "breakpoint", "class",
    "class_name", "const", "continue", "elif", "else", "enum", "extends",
    "for", "func", "if", "in", "is", "match", "not", "or", "pass",
    "preload", "return", "self", "signal", "static", "super", "var", "while",
}

#: Публичный `kind` -> вид объявления в парсере: парсер зовёт константу
#: `constant`, а инструмент — `const` (так его понимает модель).
KIND_TO_DECL = {"const": "constant", "enum": "enum"}

#: Что парсер вообще объявляет: нужно для подсказки «что есть в файле».
DECL_KINDS = {"class_name", "class", "function", "signal", "variable",
              "constant", "enum", "enum_member", "parameter"}

IDENTIFIER = re.compile(r"^[^\W\d]\w*$", re.U)
LOCATOR = re.compile(r"^(res://.+\.(?i:gd|cs)):(\d+)(?::(\d+))?$")


class Query(object):
    """Разобранный запрос: что искать и где объявление."""

    __slots__ = ("kind", "old_name", "new_name", "declaration", "path", "line",
                 "column", "mode", "allow_unverified")

    def __init__(self, kind, old_name, new_name, declaration, path, line, column,
                 mode="strict", allow_unverified=False):
        self.kind = kind
        self.old_name = old_name
        self.new_name = new_name
        self.declaration = declaration
        self.path = path
        self.line = line
        self.column = column
        self.mode = mode
        self.allow_unverified = allow_unverified


def build_query(kind, old_name, new_name, declaration):
    """Проверить запрос по правилам эталона; ошибки — `invalid_input`."""
    path, line, column = parse_locator(declaration)
    kind_text, name = validate_symbol(kind, old_name, allow_cs=path.lower().endswith('.cs'))
    new_text = str(new_name or "").strip()
    if new_text and (not IDENTIFIER.match(new_text) or new_text in KEYWORDS):
        raise AppError("invalid_input",
                       "new_name не является допустимым идентификатором GDScript",
                       hint="new_name нужен только analyze_rename: для поиска его можно не передавать")
    return Query(kind_text, name, new_text, declaration, path, line, column)


def validate_symbol(kind, old_name, *, allow_cs=False):
    kind_text = str(kind or "").strip()
    name = str(old_name or "").strip()
    if kind_text not in KINDS:
        raise AppError("invalid_input",
                       "kind должен быть одним из: %s" % ", ".join(sorted(KINDS)),
                       hint="Вид символа берётся из объявления")
    if allow_cs:
        name = name.removeprefix('@')
    if not IDENTIFIER.match(name) or (not allow_cs and name in KEYWORDS):
        raise AppError("invalid_input",
                       "old_name не является допустимым идентификатором",
                       hint="Имя символа — как в объявлении, без кавычек")
    return kind_text, name


def parse_locator(declaration):
    """`res://path.gd:LINE[:COL]` → `(path, line, column|None)`."""
    raw = str(declaration or "").strip().replace("\\", "/")
    match = LOCATOR.match(raw)
    if not match:
        raise AppError("invalid_input",
                       "declaration должен иметь вид res://path.gd:line[:column] или res://path.cs:line[:column]",
                       hint="Строка объявления — из search или functions")
    line = int(match.group(2))
    column = int(match.group(3)) if match.group(3) else None
    if line < 1 or (column is not None and column < 1):
        raise AppError("invalid_input",
                       "Строка и колонка declaration должны быть положительными")
    return match.group(1), line, column


def declaration_kind(kind):
    """Вид объявления в парсере для публичного `kind`."""
    return KIND_TO_DECL.get(kind, kind)


def locate(declarations, query):
    """Единственное объявление по locator'у или `not_found` со списком имён."""
    candidates = [item for item in declarations
                  if item.get("path") == query.path and item.get("line") == query.line
                  and item.get("kind") == declaration_kind(query.kind)
                  and item.get("name") == query.old_name
                  and (query.column is None or item.get("column") == query.column)]
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates)>1 and query.path.lower().endswith('.cs'):
        locators = ', '.join('%s:%d:%d' % (query.path, query.line, d['column']) for d in candidates[:8])
        raise AppError('invalid_input', 'Несколько объявлений на строке: '+locators,
                       hint='Уточните колонку имени в declaration.')
    available = sorted({item.get("name") for item in declarations
                        if item.get("path") == query.path
                        and item.get("kind") in DECL_KINDS and item.get("name")})
    raise AppError(
        "not_found",
        "В %s:%d нет объявления вида %s с именем %s. Объявления этого скрипта: %s."
        % (query.path, query.line, query.kind, query.old_name,
           ", ".join(available[:12]) or "нет"),
        hint="Возьми точную строку объявления из search или functions")
