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
    'remove': 'remove removing removal delete deletion destroy destruction break erase clear dig mine',
    'save': 'save saving persist store serialize write',
    'jump': 'jump jumps jumping airborne midair air',
    'animation': 'animation animations anim animate animated animating',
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
    'jump': r'прыж\w*|прыга\w*|воздух\w*',
    'animation': r'анимаци\w*|анимиров\w*',
}
OBJECTS = {'ledge', 'ladder', 'hang', 'block', 'pose'}
_ACTIONS = {'grab', 'climb', 'remove', 'save'}
_CAMEL = re.compile(r'(?<=[a-zа-яё0-9])(?=[A-ZА-ЯЁ])|(?<=[A-Z])(?=[A-Z][a-z])')
_STEMS = {key: re.compile(pattern) for key, pattern in _RU.items()}


def words(identifier):
    return set(re.findall(r'[a-zа-я]+', _CAMEL.sub(' ', identifier).lower().replace('ё', 'е')))


def concepts(parts):
    found = {_EN[word] for word in parts if word in _EN}
    for word in parts:
        if not word.isascii():
            found.update(k for k, pattern in _STEMS.items() if pattern.fullmatch(word))
    return found


def intent(query):
    text = query.strip().casefold().replace('ё', 'е')
    if len(text) > 512 or any(c in text for c in '/\\_():') or re.search(r'\.\w', text):
        return None
    tokens = set(re.findall(r'[^\W_]+', text))
    terms = concepts(tokens)
    objects, actions = terms & OBJECTS, terms & _ACTIONS
    if len(objects) != 1 or len(actions) > 1:
        return None
    if not actions and 'animation' not in terms and text not in ('ladder', 'лестница'):
        return None
    return frozenset(terms)


def possible_source(terms, text):
    # Over-include comments and word fragments here. Only the lexer can confirm a hit.
    lower = text.lower().replace('ё', 'е')
    return all(any(word in lower for word in _WORDS[key].split()) or
               (not lower.isascii() and _STEMS[key].search(lower)) for key in terms)
