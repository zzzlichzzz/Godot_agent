"""Project only the presence of named autoloads, never their scripts, into Godot."""
from dataclasses import dataclass
import re

from python.kernel.errors import AppError


_HEADER = re.compile(rb'\[([^\]\r\n]+)\][ \t]*(?:;.*)?')
_ENTRY = re.compile(rb'([A-Za-z_][A-Za-z_0-9]*)[ \t]*=[ \t]*"\*?(?:res|uid)://[^"\\\x00-\x1f]+"[ \t]*(?:;.*)?')
_QUOTED_OR_COMMENT = re.compile(rb'"(?:[^"\\]|\\.)*"|;.*')


def removes_only(action):
    ops = action.get('operations')
    return (action['action'] == 'edit_project_settings' and bool(ops)
            and all(op.get('op') == 'remove_autoload' for op in ops))


def _ambiguous():
    raise AppError('denied', 'Не удалось однозначно определить записи [autoload] в project.godot.',
                   hint='Проверьте формат и повторяющиеся имена автозагрузок в настройках Godot.')


@dataclass(frozen=True)
class AutoloadRemoval:
    names: tuple
    after: bytes

    @classmethod
    def capture(cls, raw, action):
        wanted = {op['name'] for op in action['operations']}
        found = set()
        removed = []
        kept = []
        inside = seen = False
        for i, original in enumerate(raw.split(b'\n')):
            line = (original.removeprefix(b'\xef\xbb\xbf') if i == 0 else original).strip(b' \t\r')
            if line and not line.startswith(b';'):
                # Do not interpret a section-like line inside a multiline string.
                if b'"' in _QUOTED_OR_COMMENT.sub(b'', line) or b'\r' in line:
                    _ambiguous()
                header = _HEADER.fullmatch(line)
                if header:
                    inside = header[1] == b'autoload'
                    if header[1].strip().lower() == b'autoload' and (not inside or seen):
                        _ambiguous()
                    seen |= inside
                elif line.startswith((b'[autoload', b'autoload/')):
                    _ambiguous()
                elif inside:
                    entry = _ENTRY.fullmatch(line)
                    if not entry:
                        _ambiguous()
                    name = entry[1].decode('ascii')
                    if name in found:
                        _ambiguous()
                    found.add(name)
                    if name in wanted:
                        removed.append(name)
                        continue
            kept.append(original)
        return cls(tuple(removed), b'\n'.join(kept))

    def verify(self, preview, result):
        if (preview.get('effective_operation_count') != len(self.names)
                or bool(result.get('already_satisfied')) != (not self.names)):
            raise AppError('conflict', 'Godot не подтвердил состав удаляемых автозагрузок.')
