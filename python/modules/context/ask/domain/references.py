"""Bounded C# declaration and file cards over an authorized script stream."""
import re
from typing import NamedTuple

from python.formats import gdscript
from python.formats.csharp import IncompleteSource, ParserUnavailable
from python.formats.csharp.references import bound_type, references
from python.formats.csharp.symbols import field, index

from .core import LIMITS


class Target(NamedTuple):
    path: str = ''
    owner: str = ''
    name: str = ''

    def matches(self, path):
        if self.path.startswith('res://') or '/' in self.path:
            return path == self.path.removeprefix('res://')
        return path.rsplit('/', 1)[-1] == self.path


def target(query):
    text = query.strip()
    if text.lower().endswith('.cs'):
        path = text.removeprefix('res://').replace('\\', '/')
        return Target(path=('res://' if text.startswith('res://') else '') + path)
    if len(text) > 512 or text.lower().endswith((
            '.gd', '.godot', '.tscn', '.tres', '.cfg', '.md', '.txt', '.json', '.import', '.gdshader', '.uid')):
        return None
    text = re.sub(r'^(?:где (?:объявлен[аоы]?|вызывают|вызывается|используется)|'
                  r'where (?:is|are)|(?:find )?callers (?:of|for))\s+', '', text, flags=re.I)
    text = re.sub(r'\s+(?:called|defined|declared|used)\??$', '', text, flags=re.I)
    owner, _, name = text.rstrip('?').removesuffix('()').rpartition('.')
    name = name.removeprefix('@')
    if name.isidentifier() and (not owner or all(part.isidentifier() for part in owner.split('.'))):
        return Target(owner=owner, name=name)
    return None


def _signature(decl, data):
    node = decl['node']
    if node.type == 'variable_declarator':
        return (decl['type'] + ' ' + decl['name']).strip()[:160]
    body = field(node, 'body') or field(node, 'accessors')
    start = next((n.start_byte for n in node.children if n.type not in ('attribute_list', 'comment')), node.start_byte)
    end = body.start_byte if body else next((c.start_byte for c in node.children if c.type == '='), node.end_byte)
    text = ' '.join(data[start:end].decode('utf-8').split()) or decl['name']
    return text[:157] + '…' if len(text) > 160 else text


def _gd(text, name):
    facts = gdscript.parse(text)
    for decl in facts['declarations']:
        if decl['name'] == name and decl['kind'] in ('function', 'signal', 'class_name'):
            yield 'declaration', decl['line']
    for ref in facts['references']:
        if (ref['name'] == name and ref['context'] in ('call', 'member') and
                text[ref['end']:].lstrip().startswith('(')):
            yield 'caller', ref['line']


def _other_owner(ref, owner, competitors):
    if not owner:
        return False
    resolved = ref['owner'] if ref['receiver'] in ('', 'this') else bound_type(ref, competitors)
    return resolved in competitors and not ('.' + resolved).endswith('.' + owner)


def _owners(name, scripts):
    # A competing type can be declared after its callers. Revisit the permitted
    # in-memory C# snapshot instead of retaining an unbounded list of references.
    owners = set()
    for path, text in scripts:
        if not text or name not in text:
            continue
        try:
            entry = index(text, path)
        except (ParserUnavailable, IncompleteSource):
            continue  # The main pass reports incomplete coverage.
        owners.update(d['owner'] for d in entry['declarations'] if d['name'] == name and
                      d['kind'] in ('function', 'signal') and not d.get('local'))
    return owners


def _render(budget, rows, warnings, more):
    cap = max(LIMITS['budget_chars_min'], budget)
    tail = '… Показаны не все результаты.'
    lines = ['C# · ' + ' '.join(warnings)]
    left = cap - len(lines[0]) - len(tail) - 1
    for row in rows:
        if len(row) + 1 > left:
            more = True
            break
        lines.append(row)
        left -= len(row) + 1
    if more:
        lines.append(tail)
    return '\n'.join(lines)


def describe(query, budget, sources, incomplete, csharp_sources):
    """Return None for the original reference path unless C# supplied project evidence."""
    limit = LIMITS['signatures_per_file'] if query.path else LIMITS['card_declarations']
    declarations, callers, gd = [], [], []
    files, methods = [], 0
    competitors = _owners(query.name, csharp_sources()) if query.owner else set()
    native = False
    conditional = more = matched = False
    for path, text in sources:
        if query.path and not query.matches(path):
            continue
        if text is None:
            incomplete = True
            continue
        if query.name and query.name not in text:
            continue
        if path.lower().endswith('.gd'):
            native = True
            lines = text.split('\n')
            for role, n in _gd(text, query.name):
                if role == 'declaration' and not query.owner:
                    if len(gd) < limit:
                        gd.append(f'res://{path}:{n} {lines[n-1].strip()[:160]}')
                    else:
                        more = True
                elif role == 'caller':
                    if len(callers) < LIMITS['callers']:
                        callers.append(f'res://{path}:{n} {lines[n-1].strip()[:120]}')
                    else:
                        more = True
            continue
        try:
            entry = index(text, path)
        except (ParserUnavailable, IncompleteSource):
            incomplete = True
            continue
        if query.path:
            matched = True
            files.append(path)
        for decl in entry['declarations']:
            if query.name and decl['name'] != query.name:
                continue
            if query.owner and not ('.' + decl['owner']).endswith('.' + query.owner):
                continue
            matched = True
            conditional |= decl['conditional']
            if decl['kind'] == 'function' and not query.path:
                methods += 1
            if len(declarations) < limit:
                pos = f"res://{path}:{decl['line']}:{decl['column']}"
                declarations.append(pos + ' ' + _signature(decl, entry['data']))
            else:
                more = True
        if query.path:
            continue
        lines = text.split('\n')
        for ref in references(entry, {query.name}):
            if ref['context'] != 'call' or ref['local']:
                continue
            if _other_owner(ref, query.owner, competitors):
                continue
            matched = True
            conditional |= ref['conditional']
            if len(callers) >= LIMITS['callers']:
                more = True
                break
            n = ref['line']
            callers.append(f"res://{path}:{n}:{ref['column']} {lines[n-1].strip()[:120]}")
    if not matched and (not incomplete or native):
        return None
    notes = ['Объявления.' if declarations or gd else 'В проверенном коде объявления не найдены.']
    if methods > 1:
        notes.append('Несколько методов: уточните тип и перегрузку.')
    if incomplete:
        notes.append('Проверена только часть исходников.')
    if conditional:
        notes.append('Активные ветви #if не определены.')
    rows = declarations + gd
    if not rows and files:
        more |= len(files) > LIMITS['structure_files']
        rows = ['res://' + p + ' · нет объявлений' for p in sorted(files)[:LIMITS['structure_files']]]
    if callers:
        rows.extend(['Возможные вызовы по имени:', *callers])
    return _render(budget, rows, notes, more)
