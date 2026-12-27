"""Reject a bad model proposal before it becomes a ticket or a prepared plan."""
from python.kernel.errors import AppError
from ..domain.packages import mixed
import re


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

    def ask(self,number,message):
        # A clarification is not a failed proposal: it must not consume the one repair.
        if number>=self.limit:
            raise model_error(message+' Предложение не выполнено.')
        return message


def plan_error(action,parts):
    if parts and (not action or action.get('action')!='plan'):
        return 'Ожидалась заключительная часть плана.'
    if action and action.get('action')=='plan':
        steps=action.get('steps')
        if (type(action.get('continues',False)) is not bool or not isinstance(steps,list)
                or not steps or len(parts)+len(steps)>100 or not all(isinstance(s,dict) for s in steps)):
            return 'План должен содержать от 1 до 100 шагов-объектов; continues — логическое значение.'
        if (parts or action.get('continues')) and mixed(dict(action,steps=parts+steps)):
            return 'Смешанный пакет должен быть одним законченным plan.steps без continues и частей.'


def judge_hint(checked,action):
    if checked.get('action')!=action:return 'Проверенное действие не совпало с предложением.'
    for finding in checked.get('blocking',[]):
        step=finding.get('step'); prefix=f'Шаг {step}: ' if action.get('action')=='plan' and type(step) is int and 1<=step<=100 else ''
        message=finding.get('message',''); category=finding.get('category')
        hint=validation_reason(message,finding.get('details'))
        if hint: return prefix+hint
        if category in CATEGORIES: return prefix+CATEGORIES[category]
    return 'Действие не прошло проверку схемы или проекта.'


PATCH='В patch_file поле search должно совпадать с текстом файла ровно один раз. Если нужен контекст, запроси чтение.'


def validation_reason(message,details=None):
    # Only trusted descriptions, field names and bounded numbers may leave the validator.
    counted=re.fullmatch(r'patch search occurs (0|[1-9][0-9]{0,9}) times, expected exactly 1',message)
    count=int(counted[1]) if counted else None
    if message.startswith('patch_file должен иметь одно точное совпадение:') and isinstance(details,dict):
        count=details.get('match_count')
    if type(count) is int and 0<=count<=2147483647 and count!=1:
        counted=('Текст search не найден (0 совпадений). Прочитай актуальный файл и составь точный патч.' if count==0
                 else f'Найдено несколько совпадений search ({count}). Добавь уникальный контекст.')
        return counted+' '+PATCH
    for starts,hint in REASONS:
        if message.startswith(starts): return hint
    field=re.match(r'^(transaction|операция [1-9][0-9]?|проверка [1-9][0-9]?) содержит неизвестные поля:',message)
    if field: return field[1]+': есть неподдерживаемое поле. Сверь поля с форматом этой операции.'
    for pattern,hint in INDEXED:
        match=re.fullmatch(pattern,message)
        if match:return hint.format(match[1])
    lint=re.search(r'(?:^| не прошёл локальную проверку: )строка ([1-9][0-9]{0,5}): (.*)',message)
    if lint:
        for fragment,hint in LINT:
            if fragment in lint[2]:return f'GDScript, строка {lint[1]}: {hint}.'
        return f'GDScript, строка {lint[1]}: код не прошёл локальную проверку.'


INDEXED=((r'Операция ([1-9][0-9]?) должна быть create_file, patch_file или move_file','Операция {}: допустимы create_file, patch_file или move_file.'),
    (r'create_file ([1-9][0-9]?) не содержит text content','Операция {}: поле content в create_file должно быть строкой.'),
    (r'patch_file ([1-9][0-9]?) требует непустой search и текстовый replace','Операция {}: patch_file требует непустой search и текстовый replace.'),
    (r'Проверка ([1-9][0-9]?) не является объектом','Элемент checks №{} должен быть объектом с полями type и path.'))
LINT=(('пропущено двоеточие','добавь двоеточие в конце объявления'),('кавычк','проверь парность кавычек'),
      ('скобк','проверь парность скобок'),('закрывающая','проверь парность скобок'),('отступ','исправь отступ'),('Type Mismatch','тип значения не совпадает с объявлением'))
REASONS=(
    (('Файл для patch_file не существует в overlay:', 'patch target does not exist'),'Файл для patch_file не существует на этом шаге. Проверь путь и порядок операций.'),
    (('Источник move_file не существует:', 'move source does not exist'),'Исходный файл для move_file не существует.'),
    (('Назначение move_file уже существует:', 'move destination already exists'),'Путь назначения move_file уже занят.'),
    ('Неизвестная структурная операция:',
     'Проверь только поле op. Для операций сцены допустимы add_node, instantiate_scene, '
     'set_node_property, attach_script, connect_signal и reparent_node; сохрани остальные поля и значения.'),
    ('patch_file должен иметь одно точное совпадение:',PATCH),
    ('transaction должна содержать от 1 до','Поле operations должно быть непустым списком операций в пределах лимита transaction.'),
    (('Структурные сцены нельзя','new .tscn must','existing .tscn must','.tscn paths must'),'Для сцены .tscn используй create_scene или edit_scene.'),
    ('Файл проверки отсутствует','Указанного в checks файла нет после выполнения предложенных операций.'),
    ('Неизвестная проверка:', 'В checks допустимы только parse_script и load_scene.'),
    ('checks должен быть списком до','Поле checks должно быть списком не более чем из 32 проверок.'),
    ('parse_script принимает только .gd','В parse_script укажи файл .gd.'),
    ('load_scene принимает только .tscn','В load_scene укажи файл .tscn.'),
    ('move_file не меняет путь','Для move_file пути path и dest должны различаться.'),
    ('Некорректный', 'Путь не прошёл проверку. Укажи допустимый путь внутри проекта res://.'),
    ('action transfer is incomplete','Предложение обрезано. Пришли меньший законченный шаг.'),
)
CATEGORIES={'patch':PATCH, 'policy':'Политика доступа запрещает изменение по указанному пути.',
    'gdscript':'Предложенный GDScript не прошёл синтаксическую проверку.', 'godot_api':'Предложенный код не прошёл проверку Godot API.',
    'scene':'Структура сцены или её операции не прошли проверку.', 'resource':'Предложение не прошло проверку структуры ресурса.',
    'path':'Путь файла не прошёл проверку проекта.', 'transaction':'Набор операций не прошёл проверку transaction. Проверь операции и checks.'}


def unknown_hint(name,allowed):
    from difflib import get_close_matches
    near=get_close_matches(name,sorted(allowed),n=2,cutoff=.78) if len(name)<=64 else []
    return 'Неизвестное имя действия.'+(' Проверь написание: '+', '.join(near)+'.' if near else ' Выбери действие из списка в инструкциях.')
