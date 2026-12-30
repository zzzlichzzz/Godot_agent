"""Recognize supported gameplay descriptions; exact identifiers keep native lookup."""
import re

# Compare whole words and inflected forms (edge != knowledge).
_WORDS = {
    'ledge': 'ledge ledges edge edges lip',
    'ladder': 'ladder ladders stepladder',
    'hang': 'hang hanging',
    'block': 'block blocks voxel voxels',
    'pose': 'pose poses',
    'grab': 'grab grabs grabbing grabbable catch catching latch grip cling grapple grasp',
    'climb': 'climb climbing climbable ascend ascending ascent',
    'remove': 'remove removed removing removal delete deleted deletion destroy destruction break erase clear dig mine',
    'save': 'save saves saved saving persist store serialize write',
    'load': 'load loading restore',
    'jump': 'jump jumps jumped jumping leap hops hop',
    'air': 'airborne midair air',
    'animation': 'animation animations anim animate animated animating',
    'ground': 'ground grounded floor landing land landed',
    'wall': 'wall walls',
    'double': 'double second extra',
    'dash': 'dash dashes dashing dashed dodge dodging',
    'teleport': 'teleport teleportation teleports warp',
    'attack': 'attack attacks attacking strike strikes',
    'input': 'input inputs button buttons pressed pressing press key keypress',
    'damage': 'damage damages damaged damaging',
    'take': 'take takes taking taken receive receives receiving received suffer suffers',
    'deal': 'deal deals dealing dealt inflict inflicts inflicting inflicted',
    'shield': 'shield shields',
    'display': 'display displays displayed displaying show shows showing shown render rendered',
    'health': 'health hp life',
    'heal': 'heal heals healing healed recover recovery replenish',
    'inventory': 'inventory inventories bag backpack',
    'item': 'item items loot',
    'add': 'pick picks pickup pickups picking collect collecting collects collected add added adding append insert',
    'drop': 'drop drops dropping dropped discard throw toss',
    'use': 'use uses using used consume consumed activate',
    'craft': 'craft crafting crafts crafted',
    'weapon': 'weapon weapons gun guns rifle pistol',
    'reload': 'reload reloads reloading reloaded',
    'level': 'level levels stage checkpoint',
}
_EN = {word: key for key, group in _WORDS.items() for word in group.split()}
_RU = {
    'ledge': r'(?:у|вы)ступ(?:а|у|ом|е|ы|ов|ах|ам|ами)?|кра(?:й|я|ю|ем)',
    'ladder': r'лестниц\w*|стремян(?:к\w*|ок)',
    'hang': r'вис(?:а|е|у|ит|еть|я|ом)?',
    'block': r'блок(?:а|е|и|ов|ом|ами)?|воксел\w*',
    'pose': r'поз(?:а|у|е|ы|ой|ами)?',
    'grab': r'(?:за|у|с)?хват\w*|(?:за|у|при)?цеп\w*',
    'climb': r'подъем\w*|подн(?:я|им)\w*|вз(?:обр|бир)\w*|караб\w*|лаз(?:ить|ани\w*)|лез\w*|залез\w*',
    'remove': r'удал\w*|стереть|убир\w*|убрать|разруш\w*|слом\w*|уничтож\w*',
    'save': r'сохран\w*|запис\w*',
    'jump': r'(?:под|за|от|вы)?пры(?:ж\w*|г\w*)|скачок',
    'air': r'воздух\w*',
    'animation': r'анимаци\w*|анимиров\w*',
    'ground': r'земл\w*|пол(?:а|у|ом|е)?|приземл\w*',
    'wall': r'стен\w*',
    'double': r'двойн\w*|втор(?:ой|ого|ому|ым|ая|ую)|повторн\w*',
    'dash': r'рыв(?:ок|к\w*)|уклонени\w*|дэш\w*',
    'teleport': r'телепорт\w*',
    'attack': r'атак\w*|удар\w*',
    'input': r'ввод\w*|кноп\w*|клавиш\w*|наж(?:а|м|им)\w*',
    'damage': r'урон\w*|повреждени\w*',
    'take': r'получ\w*|принима\w*',
    'deal': r'нан(?:ос|ес)\w*|нанести|причин\w*',
    'shield': r'щит\w*',
    'display': r'(?:по)?каз(?:ыв|ат)\w*|отображ\w*|отобраз\w*|вывод\w*|показ\w*',
    'health': r'здоров\w*|жизн\w*|хп',
    'heal': r'(?:вы|по|ис)?леч\w*|исцел\w*|восстан(?:ов|авл)\w*',
    'inventory': r'инвентар\w*|сумк\w*|рюкзак\w*',
    'item': r'предмет\w*|вещ\w*|добыч\w*|лут\w*',
    'add': r'под(?:обра|бира|бор)\w*|соб(?:ра|ира)\w*|добав\w*|положи\w*|взять|берет',
    'drop': r'вы(?:пад|брас|брос|кин)\w*|дроп\w*|броса\w*',
    'use': r'использ\w*|примен\w*|активир\w*',
    'craft': r'крафт\w*|изгот\w*|смастер\w*',
    'weapon': r'оружи\w*|ружь\w*|пистолет\w*|винтовк\w*',
    'reload': r'перезаряд\w*|перезаряж\w*',
    'level': r'уров(?:ень|н\w*)|чекпоинт\w*',
    'load': r'загруз\w*|загруж\w*',
}
OBJECTS = {'ledge', 'ladder', 'hang', 'block', 'pose'}
_ACTIONS = {'grab', 'climb', 'remove', 'save'}
_MOVES = {'jump', 'dash', 'teleport', 'attack', 'reload', 'heal'}
_ITEM_ACTIONS = {'add', 'use', 'drop', 'craft', 'remove', 'display', 'save', 'load'}
_CAMEL = re.compile(r'(?<=[a-zа-яё0-9])(?=[A-ZА-ЯЁ])|(?<=[A-Z])(?=[A-Z][a-z])')
_STEMS = {key: re.compile(pattern) for key, pattern in _RU.items()}


def words(identifier):
    return set(re.findall(r'[a-zа-я]+', _CAMEL.sub(' ', identifier).lower().replace('ё', 'е')))


def concepts(parts):
    found = {_EN[word] for word in parts if word in _EN}
    for word in parts:
        if not word.isascii():
            found.update(k for k, pattern in _STEMS.items() if pattern.fullmatch(word))
    if 'health' in found and 'restore' in parts:
        found.add('heal')
    return found


def callee_parts(identifier, external):
    """A call to target.TakeDamage describes damage dealt by this caller."""
    parts = words(identifier)
    if external and {'take', 'damage'} <= concepts(parts):
        return {'deal', 'damage'}
    return parts


def _mechanic(terms):
    """Accept an unambiguous description. Keep qualifiers such as 'wall' mandatory."""
    if 'damage' in terms:
        if len(terms & {'take', 'deal', 'display', 'block'}) > 1:
            return None
        return terms & {'take', 'deal', 'display', 'damage', 'shield', 'block', 'animation'}
    if 'item' in terms or 'inventory' in terms:
        if 'take' in terms or 'grab' in terms:
            terms.add('add')
        if len(terms & _ITEM_ACTIONS) != 1:
            return None
        return terms & (_ITEM_ACTIONS | {'item', 'inventory', 'animation'})
    if 'level' in terms and len(terms & {'save', 'load'}) == 1:
        return terms & {'save', 'load', 'level'}
    if len(terms & _MOVES) == 1:
        return terms & (_MOVES | {'ground', 'wall', 'air', 'double', 'weapon', 'input', 'animation'})
    return None


def intent(query):
    text = query.strip().casefold().replace('ё', 'е')
    if len(text) > 512 or any(c in text for c in '/\\_():') or re.search(r'\.\w', text):
        return None
    if re.search(r'[a-zа-яё][A-ZА-ЯЁ]', query) or re.search(
            r'\b(called|defined|declared|callers|вызывается|вызывают|объявлен\w*)\b', text) or re.fullmatch(
            r'(?:where (?:is|are) \w+(?: used)?|где используется \w+)\??', text):
        return None
    tokens = set(re.findall(r'[^\W_]+', text))
    terms = concepts(tokens)
    objects, actions = terms & OBJECTS, terms & _ACTIONS
    if not objects or 'damage' in terms:
        if len(tokens) < 2:
            return None
        mechanic = _mechanic(terms)
        return frozenset(mechanic) if mechanic else None
    if len(objects) != 1 or len(actions) > 1:
        return None
    if not actions and 'animation' not in terms and text not in ('ladder', 'лестница'):
        return None
    selected = objects | actions | (terms & {'animation'})
    if terms & {'air', 'jump'}:
        selected.add('airborne')
    return frozenset(selected)


def possible_source(terms, text):
    # Over-include comments and word fragments here. Only the lexer can confirm a hit.
    lower = text.lower().replace('ё', 'е')
    return all(any(word in lower for word in _WORDS[key].split()) or
               (not lower.isascii() and _STEMS[key].search(lower))
               for key in terms - {'input', 'deal', 'heal'})
