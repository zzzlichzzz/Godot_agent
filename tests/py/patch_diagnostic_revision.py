"""Exact outer source proof for counted patch metadata; no old pin is rebound."""
from hashlib import sha256
from tests.py.release_0121_revision import before_0121


PATH = 'python/substrate/editing/transaction_actions.py'
BEFORE = (19630, 'fe02a40b16974456928f0fe61bb88b961494a902878b39e7fc666351b15e1ff3')
AFTER = (20130, '0ce3f0146530451f010af50105aa6dfcd74ef4660a7955894342e40ed1f4c112')
REVERSE = (
    ('class TransactionError(RuntimeError):\n'
     '    def __init__(self, message, *, hint="", details=None):\n'
     '        super().__init__(message)\n'
     '        self.hint, self.details = hint, details or {}\n', 'class TransactionError(RuntimeError):\n    pass\n'),
    ('            if (count := text.count(operation["search"])) != 1:\n'
     '                raise TransactionError("patch_file должен иметь одно точное совпадение: %s" % path,\n'
     '                    hint="Текст search не найден. Прочитайте актуальный файл и составьте точный патч." if count == 0 else "Найдено несколько совпадений search. Добавьте уникальный контекст.",\n'
     '                    details={"match_count": count, "path": path})\n',
     '            if text.count(operation["search"]) != 1:\n'
     '                raise TransactionError("patch_file должен иметь одно точное совпадение: %s" % path)\n'),
    ('        return {"entry_id": entry_id, "changed_paths": prepared["paths"], "file_count": len(prepared["files"])}\n',
     '        return {"entry_id": entry_id, "changed_paths": prepared["paths"],\n'
     '                "file_count": len(prepared["files"])}\n'),
)


def before_patch_diagnostics(path, raw):
    if path != PATH:
        return raw
    raw = before_0121(path, raw)
    if (len(raw), sha256(raw).hexdigest()) != AFTER:
        raise ValueError('Unreviewed patch diagnostic source endpoint')
    for current, historical in REVERSE:
        current, historical = current.encode('utf-8'), historical.encode('utf-8')
        if raw.count(current) != 1:
            raise ValueError('Patch diagnostic source hunk is not unique')
        raw = raw.replace(current, historical, 1)
    if (len(raw), sha256(raw).hexdigest()) != BEFORE:
        raise ValueError('Historical patch diagnostic source preimage drifted')
    return raw
