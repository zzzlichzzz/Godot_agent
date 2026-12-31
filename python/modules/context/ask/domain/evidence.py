"""Function-local lexical evidence, with separate playback and control signals."""
from itertools import groupby
from typing import NamedTuple

from python.formats.csharp import IncompleteSource, ParserUnavailable
from python.formats.gdscript.tokens import tokenize

from .csharp_evidence import functions as cs_functions
from .core import LIMITS
from .terms import callee_parts, concepts, possible_source, words

_PLAY = {'play', 'play_backwards', 'travel', 'queue', 'animation_set_next'}
_INPUT = {'is_action_pressed', 'is_action_just_pressed', 'is_action_released',
          'is_action_just_released', 'get_action_strength', 'is_action'}
_LITERAL_CALLS = _PLAY | _INPUT | {'get_node', 'get_node_or_null'}
_LOG = {'print', 'print_debug', 'print_rich', 'printerr', 'push_warning', 'push_error'}
_MOTION = {'velocity', 'move', 'translate', 'position', 'colliding', 'impulse', 'acceleration'}
_WORLD = {'voxel', 'voxels', 'grid', 'cell', 'terrain', 'tile', 'tiles'}
_COMBAT = {'defense', 'defence', 'shield', 'parry', 'attack', 'armor', 'damage'}
# Splitting these Godot identifiers would turn text, focus and signal operations
# into evidence for an edge, a grab or a block. Keep other identifiers on the line.
_NON_GAMEPLAY = {'break', 'strip_edges', 'grab_focus', 'grab_click_focus', 'set_block_signals'}


class Fact(NamedTuple):
    number: int
    code: str
    parts: set[str]
    terms: set[str]
    playback: bool
    action: bool = False


def _implemented(rows):
    """Only a colon outside the parameter list starts the body, also for inline code."""
    depth = 0
    body = False
    for _, _, row in rows:
        for token in row:
            value = token['value']
            if body:
                if value in _LOG:
                    break
                if value not in ('pass', ';'):
                    return True
            elif value == ':' and not depth:
                body = True
            elif value == '(':
                depth += 1
            elif value == ')':
                depth -= 1
    return False


def _functions(text):
    """Start and end declarations on logical line boundaries, ignoring string contents."""
    tokens = (t for t in tokenize(text) if t['kind'] != 'newline')
    lines = text.split('\n')
    current = None
    visual_class = False
    depth = 0
    for n, group in groupby(tokens, key=lambda t: t['line']):
        row = list(group)
        raw = lines[n - 1]
        indent = len(raw) - len(raw.lstrip(' \t'))
        if not depth:
            if current and indent <= current[0]:
                yield current
                current = None
            names = [t['value'] for t in row[:4]]
            if len(names) >= 2 and names[0] == 'extends' and indent == 0:
                visual_class = names[1] in ('AnimationPlayer', 'AnimationTree')
            if names[0] == 'static':
                names = names[1:]
            if len(names) >= 3 and names[0] == 'func' and names[2] == '(':
                current = indent, n, names[1], visual_class, []
        for token in row:
            if token['kind'] == 'symbol':
                depth += int(token['value'] in ('(', '[', '{')) - int(token['value'] in (')', ']', '}'))
        if depth < 0 or any(t.get('closed') is False for t in row):
            return
        if current:
            current[-1].append((n, raw, row))
    if current and depth == 0:
        yield current


def _statement_words(parts):
    # A bare clear() may reset an unrelated widget. Require a target in the
    # same statement, e.g. blocks.clear(), clearBlock() or grid.clear_cell().
    if 'clear' in parts and not parts & _WORLD and 'block' not in concepts(parts):
        return parts - {'clear'}
    return parts


def _fact(n, raw, parts, role):
    parts = _statement_words(parts)
    terms = concepts(parts) - {'input'}
    if role == 'action':
        terms.add('input')
    elif {'not', 'on'} <= parts:
        terms -= {'ground', 'wall'}
    return Fact(n, raw.strip(), parts, terms, role == 'clip', role == 'action')


def _facts(rows):
    # Keep each direct action/clip literal separate, even with two calls on one line.
    tokens = [t for _, _, row in rows for t in row]
    values = [t['value'] for t in tokens] + ['', '', '', '']
    lines = {n: raw for n, raw, _ in rows}
    statements, literals = {}, []
    stream = enumerate(tokens)
    statement = 0
    for i, t in stream:
        n, value = t['line'], t['value']
        if value == ';':
            statement += 1
        if value == '!':
            statements.setdefault((n, statement), set()).add('not')
        if t['kind'] != 'identifier' or value in _NON_GAMEPLAY:
            continue
        call = values[i+1] == '(' and (not i or values[i-1] != 'func')
        if call and value in _LOG:
            depth = 0
            for _, arg in stream:
                depth += (arg['value'] == '(') - (arg['value'] == ')')
                if not depth:
                    break
            continue
        external = call and i >= 2 and values[i-1] == '.' and values[i-2] not in ('self', 'super')
        parts = statements.setdefault((n, statement), set())
        if call and value in _LITERAL_CALLS:
            j = i + 2 + int(values[i+2] == '&')
            literal = (j < len(tokens) and tokens[j]['kind'] == 'string'
                       and '\n' not in values[j] and values[j+1] in (',', ')'))
            if value in _PLAY:
                if not parts & {'audio', 'sound', 'sfx'}:
                    line = tokens[j]['line'] if literal else n
                    literals.append(_fact(line, lines[line], words(values[j]) if literal else set(), 'clip'))
            elif literal:
                line = tokens[j]['line']
                role = 'action' if value in _INPUT else 'code'
                literals.append(_fact(line, lines[line], words(values[j]), role))
        parts.update(callee_parts(value, external))
    facts = [_fact(n, lines[n], parts, 'code') for (n, _), parts in statements.items()
             if not parts & {'audio', 'sound', 'sfx'}]
    yield from sorted(facts + literals, key=lambda r: r.number)


def _computed_input_calls(text):
    """Return direct Input action calls whose first argument is not a literal.

    The lexer excludes comments and keeps string contents opaque, so a mention
    in prose cannot be presented as an unresolved runtime action.
    """
    tokens = [token for token in tokenize(text) if token['kind'] != 'newline']
    values = [token['value'] for token in tokens]
    lines = str(text or '').split('\n')
    found = {}
    for index, token in enumerate(tokens):
        if token['kind'] != 'identifier' or token['value'] not in _INPUT:
            continue
        if (index < 2 or values[index - 1] != '.' or values[index - 2] != 'Input'):
            continue
        if index + 1 >= len(tokens) or values[index + 1] != '(':
            continue
        first = index + 2
        if first < len(tokens) and values[first] == '&':
            first += 1
        literal = (first < len(tokens) and tokens[first]['kind'] == 'string'
                   and tokens[first].get('closed') is True
                   and first + 1 < len(tokens)
                   and values[first + 1] in (',', ')'))
        if literal:
            continue
        number = int(token['line'])
        found.setdefault(number, lines[number - 1].strip())
    return sorted(found.items())


def _select(facts, required, visual, airborne):
    # Show the declaration and the specific lines supporting the candidate.
    selected = {facts[0].number: facts[0].code}
    if airborne:
        selected[airborne[0].number] = airborne[0].code
    if 'input' in required:
        facts = [r for r in facts if not r.action or required <= r.terms]
    if visual:
        clips = [r for r in facts[1:] if r.playback]
        if clips:
            clip = max(clips, key=lambda r: len(r.terms & required))
            selected[clip.number] = clip.code
    missing = required.copy()
    for row in facts:
        if missing & row.terms:
            selected[row.number] = row.code
            missing = missing - row.terms
    if not visual:
        for row in facts[1:]:
            if not row.playback and (row.parts & _MOTION or row.terms & required or
                                     row.terms & {'health', 'inventory'} and required & {'take', 'heal', 'item'} or
                                     row.parts & {'text', 'label'} and 'display' in required or
                                     row.parts & {'ammo', 'magazine', 'clip'} and 'reload' in required):
                selected[row.number] = row.code
                if len(selected) >= 4:
                    break
    return sorted((n, code[:160] + ('…' if len(code) > 160 else ''))
                  for n, code in list(selected.items())[:4])


def _methods(text, cs):
    if cs:
        for line, name, visual_class, rows, conditional in cs_functions(text):
            facts = [_fact(*row) for row in rows]
            yield line, name, visual_class, facts, conditional
        return
    for _, line, name, visual_class, rows in _functions(text):
        if _implemented(rows):
            yield line, name, visual_class, list(_facts(rows)), False


def candidates(text, required, visual, jump, cs=False):
    for line, name, visual_class, facts, conditional in _methods(text, cs):
        if not facts or facts[0].number != line or not required <= set().union(*(r.terms for r in facts)):
            continue
        all_words = set().union(*(r.parts for r in facts))
        if 'block' in required and 'damage' not in required and all_words & _COMBAT and not all_words & _WORLD:
            continue
        activity = [r for r in facts if not r.playback]
        playback = [r for r in facts if r.playback]
        controls = set().union(*(r.terms for r in activity))
        motion = any(r.parts & _MOTION for r in activity)
        named = concepts(words(name))
        if 'input' in required:
            if not any(r.action and required <= r.terms for r in facts):
                continue
        elif required & {'jump', 'dash', 'attack', 'teleport'} and not visual:
            code = set().union(*(r.terms for r in activity if not r.action))
            if not required <= code and not any(r.parts & {'velocity', 'impulse'} for r in activity):
                continue
            if not playback and not facts[1:] and words(name) & {'play', 'sound', 'audio', 'sfx'}:
                continue
        if visual:
            if not playback and not visual_class:
                continue
            # A different clip inside a movement function is not proof of this animation.
            if not any(required <= r.terms for r in playback) and not (visual_class and required <= named):
                continue
        elif playback or visual_class:
            if not required <= controls or not (motion or 'input' in required):
                if any(required <= r.terms for r in playback) or visual_class:
                    yield None
                continue
        # Prefer a concrete jump condition over e.g. the swimming variant of the same grab.
        airborne = [r for r in facts if r.terms & {'jump', 'air'} or {'floor', 'not'} <= r.parts] if jump else []
        score = 5 * int(jump and bool(airborne)) + len(named & required) + int(motion)
        if visual:
            score += int('animation' in named or 'play' in words(name))
        yield score, line, name, _select(facts if visual else activity, required, visual, airborne), conditional


def describe(terms, budget, sources, incomplete):
    """Rank permitted source within this read only. Never infer a root cause."""
    visual = 'animation' in terms
    required = terms - {'animation', 'airborne'}
    limit = LIMITS['fragments']
    best = []
    uncertain_inputs = []
    animation_only = False
    languages = set()
    for path, text in sources:
        cs = path.lower().endswith('.cs')
        languages.add('C#' if cs else 'GDScript')
        if text is None:
            incomplete = True
            continue
        if 'input' in required:
            uncertain_inputs.extend((path, line, code)
                                    for line, code in _computed_input_calls(text))
        if not possible_source(required, text):
            continue
        try:
            for hit in candidates(text, required, visual, 'airborne' in terms, cs):
                if hit is None:
                    animation_only = True
                    continue
                score, line, name, evidence, conditional = hit
                best.append((-score, path, line, name, evidence, conditional))
                best.sort()
                del best[limit + 1:]
        except (IncompleteSource, ParserUnavailable):
            incomplete = True

    heading = 'Анимация' if visual else 'Механика'
    label = ' и '.join(sorted(languages, reverse=True)) or 'GDScript'
    lines = [heading + f' · возможные места в {label}:']
    if not best:
        lines = [f'В проверенных функциях {label} недостаточно данных для такого запроса.']
        if animation_only:
            lines.append('Найдена только анимация. Реализация управления не подтверждена.')
    if uncertain_inputs:
        unique = {}
        for path, number, code in uncertain_inputs:
            unique.setdefault((path, number), code)
        rows = sorted((path, number, code) for (path, number), code in unique.items())
        notice = ('Неопределённое имя InputMap: выражение вычисляется во время '
                  'выполнения, поэтому статический анализ не установил действие.')
        cap = max(LIMITS['budget_chars_min'], budget) - 1
        if len('\n'.join(lines)) + len(notice) + 1 <= cap:
            lines.append(notice)
            for path, number, _code in rows[:2]:
                row = f'  res://{path}:{number} (имя действия не определено)'
                if len('\n'.join(lines)) + len(row) + 1 > cap:
                    break
                lines.append(row)
            if len(rows) > 2:
                row = f'  Ещё не проверено вычисляемых вызовов: {len(rows) - 2}.'
                if len('\n'.join(lines)) + len(row) + 1 <= cap:
                    lines.append(row)
    if incomplete:
        lines.append('Проверена только часть исходников.')
    if any(row[-1] for row in best):
        lines.append('Активные ветви #if не определены.')
    tail = '… Показаны не все результаты.'
    remaining = max(LIMITS['budget_chars_min'], budget) - len('\n'.join(lines)) - len(tail) - 1
    for index, (_, path, line, name, evidence, _) in enumerate(best):
        head = f'res://{path}:{line} {name}'
        if index == limit or len(head) + 1 > remaining:
            lines.append(tail)
            break
        lines.append(head)
        remaining -= len(head) + 1
        for number, code in evidence:
            row = f'  L{number}: {code}'
            if len(row) + 1 > remaining:
                lines.append(tail)
                return '\n'.join(lines)
            lines.append(row)
            remaining -= len(row) + 1
    return '\n'.join(lines)
