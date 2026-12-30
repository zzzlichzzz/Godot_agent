"""Decode architecture map zones and match segmented globs in declaration order."""
import re


def _glob_to_re(pattern):
    """Переводит сегментный glob карты в регулярное выражение.

    `**` — любая глубина (включая «/»), `*` — в пределах сегмента, `?` — один
    символ сегмента. Ведущее `**/` допускает и нулевую глубину.
    """
    out = ['^']
    index, length = 0, len(pattern)
    while index < length:
        char = pattern[index]
        if char == '*':
            if index + 1 < length and pattern[index + 1] == '*':
                if index + 2 < length and pattern[index + 2] == '/':
                    out.append('(?:.*/)?')
                    index += 3
                    continue
                out.append('.*')
                index += 2
                continue
            out.append('[^/]*')
            index += 1
            continue
        if char == '?':
            out.append('[^/]')
            index += 1
            continue
        out.append(re.escape(char))
        index += 1
    out.append('$')
    return re.compile(''.join(out))


def load_map(data):
    """Native zone validation; caller supplies decoded data, without caches."""
    if not isinstance(data, dict) or not isinstance(data.get('zones'), list):
        return None
    compiled = []
    for zone in data['zones']:
        if not isinstance(zone, dict):
            continue
        pattern = str(zone.get('glob') or '').strip()
        if pattern:
            compiled.append((_glob_to_re(pattern), zone))
    data['_compiled'] = compiled
    return data


def zone_for(map_data, rel_path):
    """Зона карты для пути (относительно аддона, через «/») или None."""
    if not map_data:
        return None
    value = str(rel_path or '').replace('\\', '/').lstrip('/')
    for regex, zone in map_data.get('_compiled') or []:
        if regex.match(value):
            return zone
    return None
