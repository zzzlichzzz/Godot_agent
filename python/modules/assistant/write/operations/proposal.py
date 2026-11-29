"""Reject a bad model proposal before it becomes a ticket or a prepared plan."""
from python.kernel.errors import AppError


def model_error(message):
    return AppError('invalid_input',message,details={'source':'model'})


class Correction:
    def __init__(self,limit):
        self.limit=limit
        self.requested=False

    def request(self,number,message):
        if self.requested or number>=self.limit:
            raise model_error(message+' Предложение не выполнено.')
        self.requested=True
        return message+' Пришли одно исправленное предложение целиком или ответь обычным текстом.'


def plan_error(action,parts):
    if parts and (not action or action.get('action')!='plan'):
        return 'Ожидалась заключительная часть плана.'
    if action and action.get('action')=='plan':
        steps=action.get('steps')
        if (type(action.get('continues',False)) is not bool or not isinstance(steps,list)
                or not steps or len(parts)+len(steps)>100 or not all(isinstance(s,dict) for s in steps)):
            return 'План должен содержать от 1 до 100 шагов-объектов; continues — логическое значение.'


def judge_hint(checked,action):
    if checked.get('action')!=action:return 'Проверенное действие не совпало с предложением.'
    for finding in checked.get('blocking',[]):
        if finding.get('category')=='patch':
            step=finding.get('step'); prefix=f'Шаг {step}: ' if action.get('action')=='plan' and type(step) is int else ''
            return prefix+'В patch_file поле search должно совпадать с текстом файла ровно один раз. Если нужен контекст, запроси чтение.'
    return 'Действие не прошло проверку схемы или проекта.'


def unknown_hint(name,allowed):
    from difflib import get_close_matches
    near=get_close_matches(name,sorted(allowed),n=2,cutoff=.78) if len(name)<=64 else []
    return 'Неизвестное имя действия.'+(' Проверь написание: '+', '.join(near)+'.' if near else ' Выбери действие из списка в инструкциях.')
