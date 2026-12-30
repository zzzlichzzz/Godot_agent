"""Pure native architecture-map policies; decoded data, fresh index (B7)."""
from python.formats.architecture_map import load_map, zone_for
from python.formats.python_inventory import public_names

_SKIP_DIRS = {'__pycache__', 'dist', 'minilich_brain', 'parser_corpus',
              '.godot', 'agent_api_cache', '.git'}
_DEFAULT_LINE_LIMITS = {'line_warn': 1500, 'line_max': 2000,
                        'line_exts': ['.py', '.gd'],
                        'line_exempt_roles': ['workflow', 'generated',
                                              'tasks', 'reports']}


def core_dir_of(map_data):
    """Каталог ядра из карты (с завершающим «/»), по умолчанию godot_tools."""
    value = str((map_data or {}).get('core_dir') or 'python/godot_tools')
    return value.strip('/').replace('\\', '/') + '/'


def line_policy(map_data):
    """Лимиты размера файла из карты (`limits`) с безопасными значениями.

    Возвращает {"warn": int, "max": int, "exts": [".py", ...],
    "exempt_roles": [...]}. Битые значения и отсутствие карты — дефолт:
    предупреждение 1500 строк, лимит 2000, .py/.gd, генерируемые зоны не
    считаем (их размер диктует экспортёр, а не автор кода).
    """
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
    exts = [str(item).lower() for item in exts
            if str(item).strip().startswith('.')] \
        if isinstance(exts, list) else []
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
    """Зона может отключить сверку имён (`check_names: false`).

    Тесты, скрипты n8n и per-site парсеры держат одноимённые локальные
    помощники (`Driver`, `extract_answer`, `load_invoker`) — это норма их
    жанра, а не дубль функциональности ядра.
    """
    zone = zone_for(map_data, rel_path) or {}
    return str(zone.get('check_names', True)).lower() != 'false'


def eligible(rel):
    return (rel.lower().endswith('.py') and
            not any(p in _SKIP_DIRS or p.startswith('.') for p in rel.split('/')[:-1]))


def name_index(sources):
    """Native sorted index from injected source bytes; no persistent snapshot."""
    index = {}
    for rel, raw in sorted(sources):
        if not eligible(rel):
            continue
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            continue
        names = public_names(text)
        if not names:
            continue
        for name, kind in names:
            index.setdefault(name, []).append((rel, kind))
    return index
