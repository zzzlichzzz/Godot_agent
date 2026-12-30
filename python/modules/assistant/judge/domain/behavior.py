"""Compare a caller's ordered checks. Neither the answer nor the project supplies observations."""
from python.kernel.errors import AppError
from python.kernel.schema import validate


MAX_STEPS = 32
_GOAL = {'type': 'string', 'minLength': 1, 'maxLength': 500}
_LABEL = {'type': 'string', 'minLength': 1, 'maxLength': 100}
_EVENTS = {'type': 'array', 'items': {'type': 'boolean'}, 'maxItems': MAX_STEPS}
_INDEX = {'type': 'integer', 'minimum': 1, 'maximum': MAX_STEPS}
_INPUT = {'goal': _GOAL, 'steps': dict(_EVENTS, items=_LABEL, minItems=1),
          'expected': dict(_EVENTS, minItems=1), 'observed': _EVENTS}
SCENARIO = {'type': 'object', 'properties': _INPUT, 'required': ['goal', 'expected'],
            'additionalProperties': False,
            'description': 'Условия задачи и результаты отдельной проверки по порядку. '
                           'Укажите по одной метке steps на условие или опустите steps. '
                           'До проверки опустите observed. Не берите значения из ответа модели.'}
_DIFFERENCE = {'type': 'object', 'properties': {
    'step': _INDEX, 'expected': {'type': ['boolean', 'null']}, 'observed': {'type': 'boolean'}},
    'required': ['step', 'expected', 'observed'], 'additionalProperties': False}
_OUTPUT = {**_INPUT, 'source': {'type': 'string', 'enum': ['none', 'caller']},
           'status': {'type': 'string', 'enum': ['matched', 'mismatch', 'unverified']},
           'differences': {'type': 'array', 'items': _DIFFERENCE, 'maxItems': MAX_STEPS},
           'next_step': {'type': 'string'}}
BEHAVIOR = {'type': 'object', 'properties': _OUTPUT, 'required': list(_OUTPUT), 'additionalProperties': False}


def check(scenario):
    if validate(scenario, SCENARIO):
        raise AppError('invalid_input', 'Нужны цель и от 1 до 32 ожидаемых результатов true/false.')
    if 'steps' in scenario and len(scenario['steps']) != len(scenario['expected']):
        raise AppError('invalid_input', 'Число меток steps должно совпадать с числом условий expected.')
    for value in (scenario['goal'], *scenario.get('steps', [])):
        if not value.strip() or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value):
            raise AppError('invalid_input', 'Цель и названия шагов должны быть непустыми строками без управляющих символов.')


def _step(steps, index):
    if index <= len(steps) and steps[index-1] != str(index):
        return f'{index} («{steps[index-1]}»)'
    return str(index)


def _outcome(expected, observed, steps, differences):
    if differences:
        first = differences[0]
        index = first['step']
        if first['expected'] is None:
            return 'mismatch', f'Проверьте причину лишнего события на шаге {index} и повторите сценарий.'
        wanted = 'должно произойти' if first['expected'] else 'не должно произойти'
        return 'mismatch', (f'Проверьте условие на шаге {_step(steps, index)}: событие {wanted}. '
                            'Повторите сценарий после исправления.')
    if len(observed) < len(expected):
        return 'unverified', (f'Нет наблюдения для шага {_step(steps, len(observed)+1)}. '
                              'Выполните отдельную разрешённую проверку и передайте все результаты в observed.')
    return 'matched', ''


def assess(result, scenario):
    expected, observed = scenario['expected'], scenario.get('observed', [])
    steps = scenario.get('steps') or [str(i+1) for i in range(len(expected))]
    differences = []
    for index, actual in enumerate(observed):
        wanted = expected[index] if index < len(expected) else None
        if actual != wanted:
            differences.append(dict(step=index+1, expected=wanted, observed=actual))
    status, hint = _outcome(expected, observed, steps, differences)
    behavior = dict(goal=scenario['goal'], expected=expected, observed=observed, steps=steps,
                    source='caller' if observed else 'none', status=status, differences=differences, next_step=hint)
    if status == 'matched':
        # A match cannot rescue an unsafe action or raise its structural score.
        return dict(result, behavior=behavior)
    issue = dict(severity='blocking', category='behavior', message=hint)
    return dict(result, behavior=behavior, acceptable=False, vote_eligible=False, score=0,
                blocking=[*result['blocking'], issue])
