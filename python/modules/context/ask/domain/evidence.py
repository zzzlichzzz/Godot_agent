"""Function-local lexical evidence, with separate playback and control signals."""
from itertools import groupby
from typing import NamedTuple

from python.formats.csharp import IncompleteSource, ParserUnavailable
from python.formats.gdscript.tokens import tokenize

from .csharp_evidence import functions as cs_functions
from .core import LIMITS
from .terms import concepts, possible_source, words

_PLAY = {'play', 'play_backwards', 'travel', 'queue', 'animation_set_next'}
_INPUT = {'is_action_pressed', 'is_action_just_pressed', 'is_action_released',
          'is_action_just_released', 'get_action_strength', 'get_node', 'get_node_or_null'}
_LITERAL_CALLS = _PLAY | _INPUT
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


def _implemented(rows):
    """Only a colon outside the parameter list starts the body, also for inline code."""
    depth = 0
    body = False
    for _, _, row in rows:
        for token in row:
            value = token['value']
            if body:
                if value in ('print', 'print_debug', 'push_warning'):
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


def _facts(rows):
    # A literal is evidence only as a direct input, node or animation argument.
    # Arbitrary strings (log messages, documentation, etc.) do not count.
    calls = []
    last = ''
    for n, raw, row in rows:
        parts = set()
        statement = set()
        playback = False
        for t in row:
            value = t['value']
            if t['kind'] == 'identifier' and value not in _NON_GAMEPLAY:
                statement.update(words(value))
            elif value == ';':
                parts.update(_statement_words(statement))
                statement.clear()
            elif value == '(':
                calls.append(last)
                playback |= last in _PLAY
            elif value == ')' and calls:
                calls.pop()
            elif value == ',' and calls:
                calls[-1] = ''
            elif t['kind'] == 'string' and calls and calls[-1] in _LITERAL_CALLS and '\n' not in value:
                playback |= calls[-1] in _PLAY
                statement.update(words(value))
            if value != '&':
                last = value
        parts.update(_statement_words(statement))
        terms = concepts(parts)
        visual = playback or 'animation' in terms or 'play' in parts
        if parts & {'audio', 'sound', 'sfx'} and 'animation' not in terms:
            continue
        yield Fact(n, raw.strip(), parts, terms, visual)


def _select(facts, required, visual, airborne):
    # Show the declaration and the specific lines supporting the candidate.
    selected = {facts[0].number: facts[0].code}
    if airborne:
        selected[airborne[0].number] = airborne[0].code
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
            if not row.playback and (row.parts & _MOTION or row.terms & required):
                selected[row.number] = row.code
                if len(selected) >= 4:
                    break
    return sorted((n, code[:160] + ('…' if len(code) > 160 else ''))
                  for n, code in list(selected.items())[:4])


def _methods(text, cs):
    if cs:
        for line, name, visual_class, rows, conditional in cs_functions(text):
            facts = []
            for n, raw, parts, playback in rows:
                parts = _statement_words(parts)
                facts.append(Fact(n, raw.strip(), parts, concepts(parts), playback))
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
        if 'block' in required and all_words & _COMBAT and not all_words & _WORLD:
            continue
        activity = [r for r in facts if not r.playback]
        playback = [r for r in facts if r.playback]
        controls = set().union(*(r.terms for r in activity))
        motion = any(r.parts & _MOTION for r in activity)
        named = concepts(words(name))
        if visual:
            if not playback and not visual_class:
                continue
            # A different clip inside a movement function is not proof of this animation.
            if not any(required <= r.terms for r in playback) and not (visual_class and required <= named):
                continue
        elif playback or visual_class:
            if not required <= controls or not motion:
                if any(required <= r.terms for r in playback) or visual_class:
                    yield None
                continue
        # Prefer a concrete jump condition over e.g. the swimming variant of the same grab.
        airborne = [r for r in facts if 'jump' in r.terms or {'floor', 'not'} <= r.parts] if jump else []
        score = 5 * int(jump and bool(airborne)) + len(named & required) + int(motion)
        if visual:
            score += int('animation' in named or 'play' in words(name))
        yield score, line, name, _select(facts if visual else activity, required, visual, airborne), conditional


def describe(terms, budget, sources, incomplete):
    """Rank permitted source within this read only. Never infer a root cause."""
    visual = 'animation' in terms
    required = terms - {'animation', 'jump'}
    limit = LIMITS['fragments']
    best = []
    animation_only = False
    languages = set()
    for path, text in sources:
        cs = path.lower().endswith('.cs')
        languages.add('C#' if cs else 'GDScript')
        if text is None:
            incomplete = True
            continue
        if not possible_source(required, text):
            continue
        try:
            for hit in candidates(text, required, visual, 'jump' in terms, cs):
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
