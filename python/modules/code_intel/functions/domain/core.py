"""Список и точные границы функций GDScript в переданном тексте (R-11)."""
from python.formats.gdscript.methods import layout
from python.kernel.text import normalize_newlines


def indent_width(line):
    """В эталонном формате тела табуляция считается одним символом."""
    return len(line) - len(line.lstrip(' \t'))


def list_names(text):
    """Все объявления в порядке файла, включая дубли и вложенные функции."""
    headers, _, _ = layout(normalize_newlines(text or ''))
    return [name for name, _ in headers.values()]


def extract(text, names):
    """Для каждого запроса вернуть первое объявление в каждом классе."""
    source = normalize_newlines(text or '')
    lines = source.split('\n')
    spans = _spans(lines, *layout(source))
    found, missing = [], []
    for value in names or ():
        name = str(value)
        if name not in spans:
            missing.append(name)
            continue
        for start, end in spans[name]:
            found.append(dict(name=name, snippet='\n'.join(lines[start:end+1]),
                              start_line=start+1, end_line=end+1))
    return found, missing


def _spans(lines, headers, continued, annotations):
    spans, seen = {}, set()
    end = -1
    for index, (name, owner) in headers.items():
        if index <= end:  # Вложенная функция уже входит в тело внешней.
            continue
        head = indent_width(lines[index])
        end = index
        for n in range(index+1, len(lines)):
            if not lines[n].strip():
                continue
            if n not in continued and indent_width(lines[n]) <= head:
                break
            end = n
        if (owner, name) in seen:
            continue
        seen.add((owner, name))
        start = index
        while start:
            if start-1 in annotations:
                start = annotations[start-1]
            elif start-1 not in continued and lines[start-1].lstrip().startswith('#'):
                start -= 1
            else:
                break
        spans.setdefault(name, []).append((start, end))
    return spans
