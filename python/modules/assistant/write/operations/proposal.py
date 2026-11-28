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
