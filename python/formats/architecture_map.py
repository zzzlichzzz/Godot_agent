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


_DEFAULT_LINE_LIMITS = {'line_warn': 1500, 'line_max': 2000,
                        'line_exts': ['.py', '.gd'],
                        'line_exempt_roles': ['workflow', 'generated',
                                              'tasks', 'reports']}


def core_dir_of(map_data):
    """Каталог ядра из карты (с завершающим «/»), по умолчанию godot_tools."""
    value = str((map_data or {}).get('core_dir') or 'python/godot_tools')
    return value.strip('/').replace('\\', '/') + '/'


def line_policy(map_data):
    """Лимиты размера файла из карты с безопасными значениями по умолчанию."""
    limits = (map_data or {}).get('limits')
    limits = limits if isinstance(limits, dict) else {}

    def _int(key, fallback):
        try:
            value = int(limits.get(key))
        except (TypeError, ValueError):
            return fallback
        return value if value > 0 else fallback

    warn = _int('line_warn', _DEFAULT_LINE_LIMITS['line_warn'])
    maximum = _int('line_max', _DEFAULT_LINE_LIMITS['line_max'])
    if maximum < warn:
        maximum = warn
    exts = limits.get('line_exts')
    exts = ([str(item).lower() for item in exts
             if str(item).strip().startswith('.')]
            if isinstance(exts, list) else [])
    if not exts:
        exts = list(_DEFAULT_LINE_LIMITS['line_exts'])
    roles = limits.get('line_exempt_roles')
    roles = [str(item) for item in roles if str(item).strip()] \
        if isinstance(roles, list) else list(_DEFAULT_LINE_LIMITS['line_exempt_roles'])
    return {'warn': warn, 'max': maximum, 'exts': exts,
            'exempt_roles': roles}


def count_lines(text):
    """Число строк текста (пустой текст — 0)."""
    if not text:
        return 0
    return len(str(text).splitlines())


def name_checks_enabled(map_data, rel_path):
    """Зона может отключить сверку имён (`check_names: false`)."""
    zone = zone_for(map_data, rel_path) or {}
    return str(zone.get('check_names', True)).lower() != 'false'
