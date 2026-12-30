# -*- coding: utf-8 -*-
"""Бэкенд работы по ключу API — сиблинг браузерного, не наследник.

ЧТО ЗДЕСЬ ЕСТЬ И ЧЕГО НЕТ. Есть: сборка messages, вызов транспорта, живая
трансляция в панель, разбор блока agent_action, запись истории. Нет ничего
браузерного: ни вставки текста, ни ожидания тишины DOM, ни маркера ===DONE===
как способа понять конец ответа — по API конец известен точно (finish_reason).

ТЕКСТОВЫЙ ПРОТОКОЛ ДЕЙСТВИЙ СОХРАНЁН. Основной формат — блок
```agent_action, а не нативный function calling. Ответы небольших моделей в
известных XML-обёртках tool call приводятся к той же внутренней схеме, после
чего без отдельной ветки работают parse_action_json, ref-блоки,
самоисцеление, корпус реальных сбоев и весь набор проверок действий.

ПОЧЕМУ ЗДЕСЬ ЛОВЯТСЯ ОШИБКИ, А НЕ ПРОБРАСЫВАЮТСЯ. main.py уже умеет две
вещи: показывать текст ответа пользователю и засыпать при лимите запросов
(_reply -> rate_limit). Поэтому ошибки провайдера переводятся в эти два
понятных сервера языка:
  * лимит и перегрузка -> статус для pop_rate_limit_status(), и существующий
    спящий режим повторяет запрос сам;
  * суточный лимит, неверный ключ, кончившиеся кредиты, отсутствующая
    модель, переполненный контекст -> честный текст в чат, потому что
    повторять такое бессмысленно и 500-я ошибка тут ничего не объясняет.
"""
from collections import namedtuple
import re
import time
import xml.etree.ElementTree as ET

import api_history
import editor_context
import runtime_debug
import api_keys
import anthropic_compat
import catalog
import md_to_bbcode
import openai_compat as oc
import parser_base
import providers
import rate_limit
from agent_prompts import API_CONTEXT_WINDOW, API_MAX_TOKENS

# Заглушка на месте вырезанного блока действия — ровно та же строка, что
# ставит JS-экстрактор в браузерном режиме, чтобы чат выглядел одинаково.
ACTION_PLACEHOLDER = u"\n" + md_to_bbcode.ACTION_PLACEHOLDER + u"\n"

# Как часто обновляем прогресс во время потока. Панель опрашивает /chat/progress
# раз в секунду, поэтому чаще незачем, а пересобирать строку на каждый токен —
# лишняя работа на длинном ответе.
_PROGRESS_EVERY = 0.2

_ACTION_FENCE_RE = re.compile(
    r"```[ \t]*agent_action[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
_ACTION_OPEN_RE = re.compile(r"```[ \t]*agent_action[ \t]*\r?\n", re.IGNORECASE)
_LEGACY_TOOL_RE = re.compile(
    r"<(dots_function_call|function_call|tool_call)\b[^>]*>.*?</\1>",
    re.DOTALL | re.IGNORECASE)
_LEGACY_TOOL_OPEN_RE = re.compile(
    r"<(dots_function_call|function_call|tool_call)\b[^>]*>", re.IGNORECASE)

# Статус лимита запросов держим на уровне МОДУЛЯ, а не экземпляра: main.py
# спрашивает про лимит уже после того, как обмен закончился, и бэкенд к тому
# моменту может быть создан заново. Тот же приём, что у BaseSiteParser с его
# монитором на уровне класса — один процесс, один активный обмен.
_LAST_RATE_LIMIT = {"status": None, "retry_after": None}


def pop_rate_limit_status():
    st = _LAST_RATE_LIMIT["status"]
    _LAST_RATE_LIMIT["status"] = None
    return st


def pop_retry_after():
    """Сколько секунд просил подождать провайдер (заголовок Retry-After) или
    None. Читается один раз, как и статус."""
    ra = _LAST_RATE_LIMIT["retry_after"]
    _LAST_RATE_LIMIT["retry_after"] = None
    return ra


def _note_rate_limit(status, retry_after=None):
    _LAST_RATE_LIMIT["status"] = status
    _LAST_RATE_LIMIT["retry_after"] = retry_after


# ---------------------------------------------------------------------------
# Разбор ответа модели
# ---------------------------------------------------------------------------

def split_action_block(text):
    """Отделяет блок ```agent_action от обычного текста ответа.

    Возвращает (сырое_содержимое_блока_или_None, текст_без_блока).

    Берётся ПОСЛЕДНИЙ блок — как и в браузерном режиме («last one wins»):
    модель иногда показывает пример формата, прежде чем прислать настоящее
    действие.

    Незакрытый блок обрабатывается отдельно: если модель упёрлась в лимит
    вывода посреди действия, закрывающих ``` не будет. Отдать
    parse_action_json обрезанный JSON правильнее, чем сделать вид, что
    действия не было: самоисцеление увидит поломку и попросит переслать.
    """
    src = text or ""
    matches = list(_ACTION_FENCE_RE.finditer(src))
    if matches:
        m = matches[-1]
        return m.group(1), (src[:m.start()] + src[m.end():])
    m = _ACTION_OPEN_RE.search(src)
    if m:
        return src[m.end():], src[:m.start()]
    # Некоторые небольшие модели используют XML-инструкции вместо нашего
    # текстового протокола. Извлекаем только известные обёртки, чтобы обычный
    # XML из ответа модели не превращался случайно в действие.
    legacy = list(_LEGACY_TOOL_RE.finditer(src))
    if legacy:
        m = legacy[-1]
        return m.group(0), (src[:m.start()] + src[m.end():])
    # Оборванный XML-вызов, как и незакрытый agent_action, должен попасть в
    # самоисцеление, а не отображаться пользователю как якобы готовый ответ.
    opened = list(_LEGACY_TOOL_OPEN_RE.finditer(src))
    if opened:
        m = opened[-1]
        return src[m.start():], src[:m.start()]
    return None, src


def strip_done_marker(text):
    """Убирает служебный маркер ===DONE=== из текста для пользователя.

    Делегируется parser_base: маркер — часть протокола, и его определение
    должно быть в одном месте. Своя копия регулярки означала бы, что при
    изменении маркера один из двух режимов тихо перестанет его вырезать.
    Имя приватное, но это осознанный выбор в пользу единственного источника
    истины (в будущем protocol-часть parser_base планируется вынести
    отдельным модулем — см. ОТЛОЖЕНО.md).
    """
    return parser_base._strip_done_marker(text or "")


def parse_action(raw_text):
    """Действие из ответа модели. Возвращает (action_or_None, текст_без_блока).

    Повторяет поведение браузерного пути (parser_base, «план В»), чтобы оба
    режима вели себя одинаково:
      * блок разобрался — отдаём действие;
      * блок есть, но JSON битый — отдаём {"action": "parse_error", ...}.
        Это НЕ ошибка, а сигнал: main.py по нему запускает самоисцеление и
        просит модель переслать действие;
      * блока нет вовсе — сканируем сырой текст на встроенный JSON с ключом
        "action". Мега-промпт это запрещает, но модели периодически пишут
        действие голым текстом, и терять из-за этого задачу незачем.
    """
    action_raw, prose = split_action_block(raw_text)
    if action_raw is not None:
        if _LEGACY_TOOL_OPEN_RE.match(action_raw.strip()):
            action, err = _parse_legacy_tool_call(action_raw)
            if action is not None:
                print("[api_backend] XML tool call приведён к agent_action")
                return action, prose
            print("[api_backend] XML tool call не разобран: %s" % err)
            return {"action": "parse_error", "raw": action_raw,
                    "error": err}, prose
        action, err = parser_base.parse_action_json(action_raw)
        # Словарь БЕЗ ключа "action" — тоже провал разбора. json_repair
        # чинит мусор очень настойчиво и может вернуть, например,
        # {"это": "", "не": "json"}: формально объект, а действия в нём нет.
        # Пропустить такое дальше значит показать пользователю подтверждение
        # действия без типа, которое ничего не выполнит. Честнее считать это
        # поломкой и дать самоисцелению попросить переслать действие.
        if isinstance(action, dict) and not action.get("action"):
            err = err or (u"в разобранном JSON нет обязательного поля "
                          u"\"action\" (получены ключи: %s)"
                          % u", ".join(list(action.keys())[:8]))
            action = None
        if action is None:
            print("[api_backend] JSON действия не разобран: %s" % err)
            print("[api_backend] RAW (%d симв.): %s"
                  % (len(action_raw), action_raw[:2000]))
            action = {"action": "parse_error", "raw": action_raw, "error": err}
        return action, prose
    if '"action"' in (raw_text or ""):
        for cand in parser_base._find_action_json_candidates(raw_text):
            salvaged, _ = parser_base.parse_action_json(cand)
            if salvaged is not None:
                print("[api_backend] страховка: действие найдено в тексте ответа "
                      "вне блока ```agent_action — забираю его.")
                return salvaged, prose
    return None, prose


def _parse_legacy_tool_call(raw):
    """Переводит распространённый XML function-call в нашу схему действий.

    Поддерживаем только явные обёртки, уже отобранные _LEGACY_TOOL_RE, и
    arguments-объект. Поля server_name и лишние XML-узлы игнорируются: право
    выполнять действие всё равно остаётся у обычной валидации main.py.
    """
    try:
        root = ET.fromstring(raw.strip())
    except (ET.ParseError, TypeError, ValueError) as exc:
        return None, "XML tool call повреждён: %s" % exc
    action_node = root.find(".//action")
    node = action_node if action_node is not None else root
    tool_name = (node.findtext("tool_name") or node.findtext("name") or "").strip()
    args_text = node.findtext("arguments") or "{}"
    args, err = parser_base.parse_action_json(args_text.strip())
    if not isinstance(args, dict):
        return None, ("в XML arguments ожидался JSON-объект: %s"
                      % (err or "неизвестная ошибка"))
    if not tool_name:
        return None, "в XML tool call отсутствует tool_name"
    args["action"] = tool_name
    args, fixes = parser_base.coerce_action_schema(args)
    if fixes:
        print("[api_backend] XML tool call нормализован: %s" % "; ".join(fixes))
    return args, None


def _guess_user_kind(prompt):
    """Реплика пользователя это или результат инструмента.

    Опознаётся по префиксу «[Система]», которым main.py помечает ВСЕ свои
    служебные вставки (содержимое файлов, дерево проекта, справка
    Библиотекаря, отчёты об ошибках). Вид нужен обрезке контекста: старое
    чтение файла можно схлопнуть, реплику пользователя — нельзя.
    """
    head = (prompt or "").lstrip()[:16]
    if (head.startswith(u"[Система]") or head.startswith("[System]")
            or (prompt or "").lstrip().startswith("[Godot runtime snapshot;")):
        return api_history.KIND_TOOL_RESULT
    return api_history.KIND_PROMPT


# ---------------------------------------------------------------------------
# Бюджеты токенов под КОНКРЕТНУЮ модель
#
# ОТКУДА ЗАДАЧА. Зашитые в agent_prompts числа (окно 32000, история 16000,
# вывод 8000) — это ДОГАДКА «у бесплатных моделей окно обычно 32k», и так и
# написано в комментарии рядом с ними. Каталог models.dev знает настоящие
# лимиты, и замер (19.08.2026, 502 модели наших пяти провайдеров) показал, что
# догадка неверна в ОБЕ стороны:
#
#   * у 27 моделей окно МЕНЬШЕ, чем история+вывод (24000): microsoft/phi-4 —
#     16384, deepseek/deepseek-r1-distill-llama-70b — 8192, google/gemma-2-27b-it
#     — 8192, openai/gpt-3.5-turbo-16k — 16385. Это обычные чат-модели, которые
#     пользователь вполне может выбрать, и с зашитыми числами запрос к ним
#     ГАРАНТИРОВАННО не влезал в окно — отказ провайдера посреди задачи;
#   * у 28 моделей предел ВЫВОДА меньше 8000 (до 2048): строгий провайдер
#     отвечает на такой max_tokens 400, снисходительный молча обрезает;
#   * у 472 моделей окно БОЛЬШЕ 32000 (медиана 262144 у OpenRouter, 400000 у
#     Opencode Zen) — то есть история схлопывалась в разы раньше, чем нужно.
#
# ПОЧЕМУ НЕ БЕРЁМ ОКНО ЦЕЛИКОМ. История уходит провайдеру в КАЖДОМ запросе.
# Отдать под неё половину миллионного окна значит 500k входных токенов на шаг
# агента; на модели за $15/млн это больше семи долларов за шаг, о которых никто
# не просил. Поэтому доли остаются те же, что у подобранных вручную чисел
# (история — половина окна, вывод — четверть), а рост истории ограничен
# HISTORY_CAP.
#
# ГЛАВНОЕ СВОЙСТВО: без данных каталога числа получаются РОВНО прежние
# (32000 -> 16000 и 8000). Это проверяется тестом — Этап 2 не должен менять
# поведение там, где о модели ничего не известно.
# ---------------------------------------------------------------------------

# Доли окна. Взяты из соотношения зашитых чисел: 16000/32000 и 8000/32000.
HISTORY_SHARE = 0.5
OUTPUT_SHARE = 0.25

# Потолок бюджета истории. ЗАМЕРЕНО, а не выбрано на глаз: системный блок даёт
# ~3851 токен на одном шаблоне мега-промпта (11552 символа), а один самый
# большой возможный результат инструмента — 80000 символов (TOTAL_CHAR_BUDGET),
# то есть ~26667 токенов. Вместе 30518. С кэпом 32000 одно полное чтение файла
# перестаёт вытеснять ВСЮ историю — ровно та жалоба, из-за которой числа и
# пересматриваются. Больше — это уже плата за то, чего задача не требует.
HISTORY_CAP = 32000

# Потолок длины одного ответа. Не поднимаем выше зашитых 8000 намеренно: там
# посчитано, что 8000 токенов — это 500–700 строк GDScript, то есть план на
# десяток шагов и крупный файл влезают за один ответ. Для более длинного уже
# есть многочастная передача (continues: true), а больший max_tokens на платной
# модели — просто дороже.
OUTPUT_CAP = API_MAX_TOKENS

# Минимальный осмысленный ответ: короткая фраза плюс блок ```agent_action с
# одним действием — это порядка 100–200 токенов. 512 берём с запасом.
MIN_ANSWER_TOKENS = 512

# Сколько раз просить модель ДОПИСАТЬ ответ, упёршийся в лимит вывода.
#
# ЗАЧЕМ ЭТО ЕСТЬ. finish_reason == "length" — точный факт, известный только по
# API: модель не договорила, потому что кончился её лимит вывода. Раньше он
# только помечался плашкой в чате, а разбирался с последствиями самоисцелитель:
# видел рваный JSON действия и просил модель прислать ответ ЗАНОВО. Это дороже
# ровно на один полный ответ — дописать хвост всегда дешевле, чем сгенерировать
# всё повторно.
#
# ПОЧЕМУ ЗДЕСЬ, А НЕ В main.py. Дописывание — свойство работы по ключу: в
# браузерном режиме конца ответа с такой точностью не знают и продолжение там
# просят иначе (механизм "continues": true в самом протоколе действий). Вынести
# это наружу значило бы протащить в общий слой знание, которое к браузеру не
# относится. main.py по-прежнему делает один вызов send() и получает один
# готовый ответ.
#
# Три: каждое дописывание заново отправляет весь вход (API не помнит ничего),
# поэтому четвёртая попытка стоит уже дороже, чем польза от неё.
MAX_CONTINUATIONS = 3

# Сколько раз пробовать сжать историю, когда провайдер сказал «контекст не влез».
# Два: если не помогло сжатие до 16% исходного бюджета, дело не в истории, а в
# размере самого запроса, и сжимать дальше нечего.
MAX_HISTORY_SHRINKS = 2

# Во сколько раз урезается бюджет истории на каждой попытке сжатия.
HISTORY_SHRINK_FACTOR = 0.4

# Насколько глубоко искать перехлёст между уже полученным текстом и дописанным.
# Модель просят продолжать ровно с места обрыва, но часть моделей всё равно
# повторяет последнюю фразу — этот перехлёст надо убрать, иначе он попадёт и в
# ответ, и в историю. 400 символов: больше одного абзаца никто не повторяет.
MAX_CONTINUATION_OVERLAP = 400

_CONTINUE_PROMPT = (
    u"[Система]: твой предыдущий ответ оборвался на середине — у него кончился "
    u"лимит вывода. Продолжи РОВНО с того символа, на котором остановился. Не "
    u"начинай заново, не повторяй уже присланное, не пересказывай и не "
    u"извиняйся — просто продолжай текст с места обрыва. Если обрыв случился "
    u"внутри блока ```agent_action, допиши его и закрой ``` — блок должен "
    u"остаться ОДНИМ целым блоком, а не двумя."
)


def usable_action(raw):
    """Действие из текста, если блок ЗАКРЫТ и разобрался. Иначе None.

    «Закрыт» проверяется _ACTION_FENCE_RE, который требует завершающих ```.
    Это единственный признак, по которому можно судить, что действие пришло
    целиком, а не оборвалось посреди JSON. Используется в двух местах, и они
    обязаны отвечать одинаково: спасение обрывка и решение «дописывать ли
    ответ». Если бы они расходились, агент мог бы просить продолжение у ответа,
    который уже готов к выполнению.
    """
    if not _ACTION_FENCE_RE.search(raw or ""):
        return None
    action, _ = parse_action(raw)
    if not isinstance(action, dict) or action.get("action") in (None, "parse_error"):
        return None
    return action


def _trim_overlap(head, tail):
    """Убирает из начала tail то, что повторяет конец head.

    Нужно дописыванию ответа: модель просят продолжить с места обрыва, но
    некоторые повторяют последнюю фразу или строку. Ищем самый ДЛИННЫЙ
    перехлёст, а не первый найденный: короткое совпадение вроде одной кавычки
    встречается почти всегда и обрезало бы не то.
    """
    if not head or not tail:
        return tail or u""
    limit = min(len(head), len(tail), MAX_CONTINUATION_OVERLAP)
    for n in range(limit, 0, -1):
        if head.endswith(tail[:n]):
            return tail[n:]
    return tail


def _merge_usage(base, extra):
    """Складывает отчёты о расходе токенов нескольких запросов.

    Складывать обязательно: дописывание — это отдельный оплаченный запрос, в
    котором вход уходит ЗАНОВО целиком. Показать пользователю расход только
    последнего запроса значило бы занизить счёт в разы.
    """
    if not isinstance(extra, dict):
        return base
    if not isinstance(base, dict):
        return dict(extra)
    out = dict(base)
    for field in ("prompt_tokens", "completion_tokens"):
        try:
            out[field] = int(base.get(field) or 0) + int(extra.get(field) or 0)
        except (TypeError, ValueError):
            pass
    return out


def budgets_for(provider_id, model, max_tokens=None, budget_tokens=None):
    u"""Бюджеты для конкретной модели: (max_tokens, budget_tokens, окно, откуда).

    «откуда» — "catalog", если окно взято из справочника models.dev, и ""
    (догадка), если каталог про эту модель молчит. Строка нужна вывод сервера:
    число без источника в этом проекте не показывается.

    max_tokens/budget_tokens — то, что передаёт main.py из agent_prompts. Они
    же становятся результатом, когда каталог молчит.

    ВНИМАНИЕ НА АСИММЕТРИЮ. max_tokens от вызывающей стороны — это ПОТОЛОК:
    просить у модели больше, чем попросили здесь, мы не имеем права. А
    budget_tokens — это ДОГАДКА, которую каталог и должен заменить: ограничить
    историю переданным значением значит оставить всё как было и лишить весь
    Этап 2 смысла.
    """
    fallback_out = int(max_tokens or API_MAX_TOKENS)
    fallback_hist = int(budget_tokens or api_history.DEFAULT_CONTEXT_BUDGET)
    info = {}
    try:
        info = catalog.model_info(provider_id, model)
    except Exception as e:
        # Каталог — удобство. Сломался — работаем на прежних догадках, а не
        # роняем чат.
        print("[api_backend] Каталог недоступен, беру зашитые бюджеты (%s)" % e)
    try:
        window = int(info.get("context") or 0)
    except Exception:
        window = 0
    try:
        model_out = int(info.get("max_output") or 0)
    except Exception:
        model_out = 0
    if window <= 0:
        # Про эту модель каталог ничего не знает (у OpenRouter это 62 записи из
        # 415 — варианты с суффиксами вроде «:batch»). Догадку НЕ уточняем
        # ничем: подставить сюда лимиты базовой модели значит выдать чужие числа
        # за факты об этой.
        return fallback_out, fallback_hist, API_CONTEXT_WINDOW, ""
    out = min(fallback_out, OUTPUT_CAP, int(window * OUTPUT_SHARE))
    if model_out > 0:
        # Предел вывода самой модели — жёсткий: больше него провайдер либо
        # откажет, либо обрежет ответ на середине блока действия.
        out = min(out, model_out)
    hist = min(HISTORY_CAP, int(window * HISTORY_SHARE))
    # Ни один из бюджетов не имеет смысла нулевым: у моделей с окном 480
    # (veo-3.1-*) и 512 (llama-prompt-guard) агент не заработает в любом случае,
    # но отдавать транспорту max_tokens=0 нельзя — это «без ограничения».
    return max(1, out), max(1, hist), window, "catalog"


# Что уже напечатано про бюджеты, по чату. Печатать на КАЖДЫЙ запрос нельзя:
# main.py создаёт новый ApiBackend на каждое обращение (_current_backend), и в
# журнале агента эта строка встала бы между каждым шагом. Печатаем только при
# изменении — то есть при первом запросе чата и после обновления каталога.
_budget_notes = {}


def _note_budgets(chat_id, model, out, hist, window, src):
    key = str(chat_id or "")
    value = (model, out, hist, window, src)
    if _budget_notes.get(key) == value:
        return
    if len(_budget_notes) > 64:
        # Страховка от роста: чатов за сессию может быть много, а память под
        # служебную памятку расти не должна.
        _budget_notes.clear()
    _budget_notes[key] = value
    print(u"--> Бюджеты токенов для %s: окно %d (%s), история %d, ответ %d"
          % (model or "?", window,
             u"по каталогу models.dev" if src == "catalog" else u"оценка по умолчанию",
             hist, out))


def _is_client_rejected(msg):
    """Похоже ли на «пустили бы, но не тебя»: сервис отверг программу-клиента,
    а не ключ. Смотрим по тексту, потому что HTTP-статус тут тот же 401."""
    low = str(msg or "").lower()
    return ("unauthorized client" in low or "unauthorized_client" in low
            or "client not allowed" in low or "client not supported" in low)


def describe_api_error(e, provider_name, model=u""):
    """Человеческий текст ошибки провайдера + статус для повтора.

    Возвращает (сообщение, статус_для_повтора_или_None, сколько_ждать_или_None).
    Статус нужен, чтобы отдать ошибку существующему спящему режиму в
    main.py._reply: у него уже есть нарастающие паузы и прерывание кнопкой
    «Стоп», второй такой механизм не нужен. Третье значение — заголовок
    Retry-After: провайдер знает про свои лимиты точнее нашего расписания.

    Вынесено из метода бэкенда, потому что этими же текстами отвечает кнопка
    «Проверить подключение» в настройках — иначе восемь формулировок пришлось
    бы держать в двух местах.
    """
    name = provider_name or u"провайдер"
    msg = api_keys.redact(str(e))
    if isinstance(e, oc.RateLimitError):
        if e.daily:
            # Суточный лимит: спать до его сброса бессмысленно — это часы.
            return (u"[Суточный лимит]: у «%s» закончилась суточная квота "
                    u"запросов (%s). Подождите до сброса лимита, выберите "
                    u"другую модель или другого провайдера." % (name, msg)), None, None
        return (u"[Лимит запросов]: «%s» просит подождать (%s)."
                % (name, msg)), (e.status or 429), e.retry_after
    if isinstance(e, oc.ServerError):
        # Перегрузка сервиса — повтор имеет смысл.
        return (u"[Сервис недоступен]: «%s» ответил ошибкой (%s)."
                % (name, msg)), (e.status or 503), e.retry_after
    if isinstance(e, oc.AuthError):
        # Отдельный случай: сервис отверг не ключ, а САМУ ПРОГРАММУ. Так делает
        # AgentRouter — он пускает только приложения из своего списка и узнаёт
        # их по User-Agent. Совет «проверьте ключ» здесь отправляет искать
        # причину не там: ключ можно перевыпускать сколько угодно, ничего не
        # изменится. Выдавать себя за разрешённую программу мы не будем —
        # блокируют в таком случае аккаунт пользователя.
        if _is_client_rejected(msg):
            return (u"[Клиент не в списке]: «%s» отказал не ключу, а самой "
                    u"программе (%s). Сервис принимает запросы только от "
                    u"приложений из своего списка, и Godot Agent в него пока "
                    u"не входит — мы просим разрешение на добавление. Ключ "
                    u"здесь ни при чём; пока выберите другого провайдера."
                    % (name, msg)), None, None
        return (u"[Ключ API]: «%s» отклонил ключ (%s). Проверьте ключ в "
                u"настройках — возможно, он отозван или скопирован не "
                u"полностью." % (name, msg)), None, None
    if isinstance(e, oc.ForbiddenError):
        # 403 без упоминания ключа — почти всегда посредник, а не сервис.
        # Виноватить ключ тут нельзя: человек пойдёт искать проблему не там.
        return (u"[Доступ запрещён]: «%s» ответил «%s» (HTTP 403). Про ключ "
                u"речи нет, поэтому дело, скорее всего, не в нём. Так отвечают "
                u"посредники: фильтр интернет-провайдера, антивирус с проверкой "
                u"HTTPS, корпоративный шлюз — или сам сервис блокирует регион. "
                u"Нажмите «Проверить подключение»: там показывается, кто выдал "
                u"TLS-сертификат, и по нему видно, отвечает ли настоящий сервис "
                u"или его кто-то подменяет." % (name, msg)), None, None
    if isinstance(e, oc.PaymentRequiredError):
        return (u"[Кредиты закончились]: «%s» больше не принимает запросы по "
                u"этому ключу (%s). Выберите бесплатную модель или пополните "
                u"баланс." % (name, msg)), None, None
    if isinstance(e, oc.ModelNotFoundError):
        return (u"[Модель не найдена]: «%s» не знает модель «%s» (%s). "
                u"Идентификаторы моделей меняются — обновите список в "
                u"настройках и выберите заново." % (name, model, msg)), None, None
    if isinstance(e, oc.ContextTooLongError):
        return (u"[Контекст переполнен]: диалог не влезает в окно модели (%s). "
                u"Начните новый чат — так дешевле и надёжнее, чем продолжать "
                u"этот." % msg), None, None
    if isinstance(e, oc.TransportError):
        # ПОЧЕМУ СЕТЕВОЙ СБОЙ ПОВТОРЯЕТСЯ. До модели запрос не дошёл или ответ
        # не досчитался — это ровно тот случай, для которого повтор и нужен, и
        # самый частый вид отказа по ключу: обрыв потока, тишина в потоке,
        # разорванное соединение. Раньше здесь стоял None, и один сетевой чих
        # стоил пользователю всего запроса.
        #
        # Повторяем ВСЕ TransportError, не пытаясь отделить «непроходящие»
        # (неверный адрес прокси, опечатка в base_url) от временных. Отличить
        # их можно было бы только по тексту ошибки от ОС, а угадывание по
        # тексту — та самая ненадёжность, от которой в этом проекте отказались
        # в пользу точных статусов. Цена ошибки невелика: расписание сбоя
        # короткое (rate_limit.OUTAGE_SLEEPS, около минуты на все попытки),
        # «Стоп» работает и во время паузы, и во время запроса.
        pr = api_keys.get_proxy()
        if pr.get("enabled") and pr.get("host"):
            # Если прокси включён, он сам — первый подозреваемый. Советовать
            # «укажите прокси» в этом случае значит сбивать с толку: именно так
            # и вышло, когда в поле хоста оказался адрес DNS-сервиса вместо
            # прокси.
            return (u"[Сеть]: не удалось связаться с «%s» через прокси %s:%s "
                    u"(%s). Проверьте адрес прокси: нужен обычный HTTP-прокси "
                    u"(хост и порт), а не адрес DNS-сервиса или страницы. "
                    u"Или выключите прокси и попробуйте напрямую."
                    % (name, pr.get("host"), pr.get("port") or "?", msg)), rate_limit.TRANSPORT, None
        return (u"[Сеть]: не удалось связаться с «%s» (%s). Если провайдер "
                u"недоступен в вашем регионе — укажите прокси в настройках "
                u"API-ключа." % (name, msg)), rate_limit.TRANSPORT, None
    return (u"[Ошибка API]: «%s» — %s" % (name, msg)), None, None


# Показывать расход токенов под ответом модели. В браузерном режиме такого
# понятия нет — там запросы «бесплатны» и один раз. По API это главный
# ориентир по деньгам и лимитам, поэтому цифра должна быть на виду, а не в
# логе сервера. Строка почти без слов («1234 → 567 tok · Σ 12345»), чтобы не
# зависеть от языка интерфейса: сервер отвечает панели уже готовым текстом и
# про выбранный язык не знает.
SHOW_USAGE_IN_CHAT = True

_USAGE_FMT = (u"\n[color=#888888]· %s \u2192 %s tok · \u03a3 %s"
              u" · %s \u0437\u0430\u043f\u0440.[/color]")


def _fmt_num(n):
    """Число с тонкими пробелами по три разряда: 12345 -> 12 345."""
    try:
        return u"\u2009".join(re.findall(r"\d{1,3}(?=(?:\d{3})*$)",
                                        str(int(n)))) or u"0"
    except Exception:
        return u"?"


def usage_line(usage, totals):
    """Строка расхода токенов под ответом или "" — если считать нечего.

    usage — от провайдера за ЭТОТ запрос, totals — накопленное по чату
    (api_history). Оценок здесь нет: показываем только те числа, что назвал
    сам провайдер, иначе пользователь ориентировался бы на выдумку.
    """
    if not SHOW_USAGE_IN_CHAT or not isinstance(usage, dict):
        return u""
    pin = usage.get("prompt_tokens")
    pout = usage.get("completion_tokens")
    if pin is None and pout is None:
        return u""
    tot = totals or {}
    total_tokens = int(tot.get("prompt_tokens") or 0) + int(tot.get("completion_tokens") or 0)
    return _USAGE_FMT % (_fmt_num(pin or 0), _fmt_num(pout or 0),
                         _fmt_num(total_tokens), _fmt_num(tot.get("requests") or 0))


# Пометка спасённого ответа: связь оборвалась, но блок действия успел прийти
# целиком. Пользователь обязан видеть, что ответ неполный — иначе он будет
# искать в чате объяснение, которого модель не успела дописать.
RESCUE_NOTE = (u"\n[color=#c08040]— связь с провайдером оборвалась, но блок "
               u"действия успел прийти целиком: работаю по нему. Текста "
               u"объяснения может не хватать —[/color]\n")

# Пометка обрезки лимитом ВЫВОДА модели (finish_reason == "length"). Отдельно
# от RESCUE_NOTE: это разные диагнозы — там оборвалась связь, здесь модель
# упёрлась в свой max_tokens, и лечится это разными вещами.
LENGTH_NOTE = (u"\n[color=#c08040]— ответ обрезан лимитом вывода модели —[/color]\n")

HISTORY_SAVE_WARNING = (
    u"\n[color=#c08040]История API не сохранена: ответ получен и показан, "
    u"но этот обмен отсутствует в памяти диалога и учёте токенов. "
    u"Ошибка сохранения не вызывает повтор запроса. "
    u"Проверьте хранилище истории перед продолжением."
    u"[/color]\n")

# Сколько символов недополученного ответа показать, когда повторы не помогли.
# Показываем именно НАЧАЛО: обрыв съедает конец, и первые полторы тысячи
# символов — это как раз объяснение модели, ради которого стоит смотреть на
# обрывок. Больше в чат вываливать незачем: ответ мог быть на десятки
# килобайт, а восстановить его побайтово всё равно нельзя.
PARTIAL_SHOW_LIMIT = 1500

_PARTIAL_NOTE = (u"\n\n[color=#888888]Что успело прийти до обрыва (%d симв.%s):"
                 u"[/color]\n%s")


def partial_note(partial):
    """Вставка с недополученным текстом ответа или "" — если его нет.

    Нужна на случай «повторы кончились, а ответа так и нет»: обрывок уже
    показывался в панели живой трансляцией, и заменить его сообщением об ошибке
    молча — значит на глазах пользователя стереть то, что он только что читал.

    Показывается ТОЛЬКО человеческая часть: служебный блок действия (он в
    обрывке заведомо незакрыт и не будет выполнен) и маркер ===DONE===
    вырезаются теми же функциями, что и на обычном пути. Иначе в чат уезжала бы
    стена рваного JSON, которую пользователю всё равно нечем применить.
    """
    _action_raw, prose = split_action_block(partial or "")
    raw = strip_done_marker(prose).strip()
    if not raw:
        return u""
    shown = raw[:PARTIAL_SHOW_LIMIT]
    cut = u", показано начало" if len(raw) > PARTIAL_SHOW_LIMIT else u""
    return _PARTIAL_NOTE % (len(raw), cut, md_to_bbcode.to_bbcode(shown))


# Пометка смены ключа. В чат уходит ТОЛЬКО при самой смене, а не под каждым
# ответом: это факт про деньги и квоты, который пользователь обязан знать (счёт
# теперь идёт на другой ключ), но повторять его под каждым сообщением — шум.
KEY_SWITCH_NOTE = (u"\n[color=#c08040]— ключ %s исчерпан (%s), перешёл на "
                   u"ключ %s —[/color]\n")


def should_rotate_key(e):
    """Стоит ли пробовать ДРУГОЙ ключ после этой ошибки.

    Ротация имеет смысл ровно там, где отказ относится к КЛЮЧУ, а не к сервису
    и не к запросу:
      * 429 (в том числе суточный) — квота у бесплатных тарифов считается на
        ключ, и второй ключ работает как ни в чём не бывало. Смена ключа вдобавок
        мгновенна, а пауза спящего режима — десятки секунд, поэтому пробовать
        ключи надо ДО того, как уходить спать;
      * 402 — кредиты кончились у этого ключа, у другого могут быть;
      * 401 — ключ отозван или испорчен, и это ровно тот случай, когда рабочий
        второй ключ спасает задачу.

    НЕ ротируем:
      * 5xx, обрыв связи, таймаут — сервис лежит или сеть не работает, ключ тут
        ни при чём. Перебрать ключи значило бы четыре раза постучаться в
        закрытую дверь и объявить все ключи исчерпанными;
      * 403 — почти всегда посредник (фильтр, антивирус, регион), см.
        ForbiddenError;
      * контекст не влез, модель не найдена — свойство запроса и модели;
      * «клиент не в списке» — сервис отверг саму программу по User-Agent, и
        никакой ключ этого не изменит. Статус тот же 401, поэтому проверяем
        текст: это единственное место, где без разбора текста не обойтись.
    """
    if isinstance(e, (oc.RateLimitError, oc.PaymentRequiredError)):
        return True
    if isinstance(e, oc.AuthError):
        return not _is_client_rejected(api_keys.redact(str(e)))
    return False


_SendRequest = namedtuple('_SendRequest', (
    'prompt', 'pid', 'model', 'provider', 'base_url', 'system_text', 'budget', 'max_tokens', 'cancel_cb'))


class _ReplyStream:
    """Visible text and progress for one send, including retries and continuations."""

    def __init__(self, model, progress_cb):
        self.progress_cb = progress_cb
        self.started = time.time()
        self.chunks = []
        self.chars = 0
        self.last_push = 0.0
        self.phase = u"%s отвечает" % (model.split("/")[-1] or model)

    def push(self, force=False):
        if self.progress_cb is None:
            return
        now = time.time()
        if not force and now - self.last_push < _PROGRESS_EVERY:
            return
        self.last_push = now
        self.progress_cb({"phase": self.phase, "chars": self.chars,
                          "elapsed": int(now - self.started), "stream": "".join(self.chunks)})

    def on_delta(self, piece, is_reasoning):
        if not is_reasoning:
            self.chunks.append(piece)
            self.chars += len(piece)
            self.push()

    def flush(self):
        self.push(force=True)

    def reset(self):
        self.chunks.clear()
        self.chars = 0
        self.flush()


# ---------------------------------------------------------------------------
# Бэкенд
# ---------------------------------------------------------------------------

class ApiBackend(object):
    """Отправка запроса напрямую провайдеру по ключу."""

    kind = "api"

    def __init__(self, chat_rec, base_dir, system_text_provider=None,
                 max_tokens=None, temperature=None,
                 budget_tokens=api_history.DEFAULT_CONTEXT_BUDGET,
                 silence_timeout=oc.DEFAULT_SILENCE_TIMEOUT):
        self._rec = chat_rec or {}
        self._base_dir = base_dir
        # Системный блок собирает main.py: он знает про дерево проекта,
        # архитектуру и версию движка. Бэкенд его только запрашивает —
        # иначе получилась бы кольцевая зависимость с main.py.
        self._system_text_provider = system_text_provider
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._budget_tokens = budget_tokens
        self._silence_timeout = silence_timeout
        # Пометки о сменах ключа за ЭТОТ запрос. Хранятся на экземпляре, а не
        # передаются параметром, потому что путей выхода из send() семь (успех,
        # спасение обрывка, повтор, пустой ответ, обрыв на дописывании...), и
        # каждый обязан сообщить о смене. Экземпляр живёт ровно один запрос:
        # main._current_backend создаёт его заново на каждое обращение.
        self._switch_note = u""

    # -- параметры чата (закреплены за ним при создании) --

    @property
    def provider_id(self):
        return str(self._rec.get("provider") or "")

    @property
    def model(self):
        """Модель ЭТОГО чата. Закреплена при создании и не меняется, когда
        пользователь переключает модель в настройках: смена модели посреди
        диалога меняет и стиль, и точность соблюдения формата действий, а
        разбираться потом в такой истории невозможно."""
        return str(self._rec.get("model") or "")

    @property
    def chat_id(self):
        return str(self._rec.get("id") or "")

    def describe(self):
        return "%s / %s" % (self.provider_id or "?", self.model or "?")

    def pop_rate_limit_status(self):
        return pop_rate_limit_status()

    def pop_retry_after(self):
        return pop_retry_after()

    # -- основной вызов --

    def send(self, prompt, progress_cb=None, cancel_cb=None, prefer_url=None):
        """prefer_url не используется: у чата по ключу нет страницы в браузере."""
        pid, model = self.provider_id, self.model
        base_url = providers.base_url_for(pid)
        # Провайдер мог стать недоступен уже ПОСЛЕ создания чата (например,
        # сервис ограничил список клиентов). Молча уходить в сеть за гарантией
        # отказа незачем — объясняем сразу.
        blocked = providers.unavailable_reason(pid)
        if blocked:
            provider_name = (providers.get_provider(pid) or {}).get("name") or pid
            return self._fail(
                u"[Провайдер недоступен]: «%s» — %s Создайте новый чат с другим "
                u"провайдером: модель закреплена за чатом и здесь её не сменить."
                % (provider_name, blocked))
        if not base_url or not model:
            return self._fail(
                u"[Настройки API]: у этого чата не задан %s. Откройте настройки "
                u"API-ключа и выберите провайдера и модель."
                % (u"адрес провайдера" if not base_url else u"модель"))
        env_names = providers.env_names_for(pid)
        provider = providers.get_provider(pid) or {}
        candidates = api_keys.usable_keys(pid, env_names)
        if provider.get("needs_key") and not candidates:
            # Два РАЗНЫХ состояния, и путать их нельзя. «Ключа нет» — просьба
            # его ввести. «Все ключи исчерпаны» — ключи есть, вводить нечего, и
            # предложить надо совсем другое.
            spent = api_keys.spent_keys(pid, env_names)
            if not spent:
                return self._fail(
                    u"[Настройки API]: для «%s» не задан ключ. Введите его в "
                    u"настройках API-ключа." % (provider.get("name") or pid))
            return self._fail(self._all_keys_spent_text(provider, spent))
        if not candidates:
            # Провайдеру ключ не нужен: локальный llama-server, Ollama, свой
            # адрес. Ходим с пустым ключом ровно один раз — перебирать тут
            # нечего, и индекс берём «не из файла», чтобы исчерпание случайно
            # не записалось в несуществующую запись.
            candidates = [(api_keys.ENV_KEY_INDEX, "")]

        system_text = ""
        if self._system_text_provider is not None:
            try:
                system_text = self._system_text_provider() or ""
            except Exception as e:
                print("[api_backend] Не удалось собрать системный блок: %s" % e)
        # Бюджеты считаются ЗДЕСЬ, а не в __init__: каталог мог обновиться уже
        # после создания чата (он обновляется раз в неделю внутри обхода
        # провайдеров), и брать лимиты на момент создания значило бы держать
        # устаревшие числа до конца жизни чата.
        max_tokens, budget, window, src = budgets_for(
            pid, model, self._max_tokens, self._budget_tokens)
        _note_budgets(self.chat_id, model, max_tokens, budget, window, src)
        # ОКНО ФИЗИЧЕСКИ НЕ ВМЕЩАЕТ РАБОТУ. Проверяем ДО запроса и по точному
        # размеру системного блока, а не по прикидке: у части моделей каталога
        # окно 480–8192 токенов (veo-3.1-*, llama-prompt-guard-2-*,
        # gemini-embedding-*), а один только мега-промпт — около 3900. Отправить
        # такой запрос значит заплатить за гарантированный отказ провайдера и
        # показать пользователю невнятную ошибку про длину контекста вместо
        # понятного «эта модель для агента не годится».
        sys_tokens = api_history.estimate_tokens(system_text) if system_text else 0
        if src == "catalog" and window < sys_tokens + MIN_ANSWER_TOKENS:
            return self._fail(
                u"[Модель не подходит]: окно контекста «%s» — %d токенов (по "
                u"каталогу models.dev), а одной инструкции агента нужно около "
                u"%d. Запрос заведомо не влезет. Создайте новый чат на модели с "
                u"окном хотя бы %d токенов: модель закреплена за чатом и здесь "
                u"её не сменить."
                % (model, window, sys_tokens, sys_tokens + MIN_ANSWER_TOKENS))

        stream = _ReplyStream(model, progress_cb)
        if progress_cb is not None:
            progress_cb({"phase": u"запрос к %s" % (provider.get("name") or pid),
                         "chars": 0, "elapsed": 0, "stream": ""})

        request = _SendRequest(prompt, pid, model, provider, base_url, system_text, budget, max_tokens, cancel_cb)
        return self._send_with_keys(request, candidates, stream)

    def _send_with_keys(self, request, candidates, stream):
        prompt, pid, provider = request.prompt, request.pid, request.provider
        # ЗАПРОС С ПЕРЕБОРОМ КЛЮЧЕЙ И УСАДКОЙ ИСТОРИИ.
        #
        # Порядок вложенности не случаен: ключи снаружи, усадка внутри. Отказ
        # «контекст не влез» относится к ЗАПРОСУ и повторится с любым ключом —
        # значит сжимать надо до того, как объявлять ключ негодным. А отказ по
        # квоте относится к КЛЮЧУ, и сжимать историю в ответ на него бессмысленно.
        #
        # Смена ключа происходит БЕЗ ПАУЗЫ: она мгновенна, а пауза спящего
        # режима — десятки секунд. Спящий режим включится только когда кончатся
        # все ключи (тогда наружу уйдёт статус повтора), и это правильный
        # порядок: сначала бесплатное, потом ожидание.
        for pos, (key_index, candidate) in enumerate(candidates):
            try:
                res, messages = self._stream_with_shrink(
                    request.base_url, candidate, request.system_text, prompt, request.budget, request.max_tokens,
                    stream.on_delta, request.cancel_cb, stream.reset, stream.flush)
            except oc.Cancelled:
                # Переводим в исключение, которое main.py уже умеет обрабатывать.
                raise parser_base.ParserCancelled(u"Остановлено пользователем.")
            except api_history.ApiHistoryError as e:
                print("[api_backend] %s" % e)
                return self._fail(
                    u"[История API недоступна]: история повреждена или не читается. "
                    u"Запрос не отправлен. Восстановите файл истории или начните "
                    u"новый чат; существующая история не изменена.")
            except oc.ApiError as e:
                if not should_rotate_key(e):
                    # Ключ не виноват (сервис, сеть, посредник, сам запрос) —
                    # перебирать остальные незачем.
                    return self._handle_api_error(e, provider, prompt=prompt,
                                                  partial=u"".join(stream.chunks))
                spent_mask = api_keys.mask(candidate)
                api_keys.note_key_exhausted(
                    pid, key_index, reason=api_keys.redact(str(e)),
                    retry_after=getattr(e, "retry_after", None))
                if pos + 1 >= len(candidates):
                    # Это был последний ключ. Отдаём ошибку как есть: если это
                    # 429, спящий режим ещё подождёт и попробует снова, а к тому
                    # времени сроки у ключей могут истечь.
                    return self._handle_api_error(e, provider, prompt=prompt,
                                                  partial=u"".join(stream.chunks))
                next_mask = api_keys.mask(candidates[pos + 1][1])
                self._switch_note += KEY_SWITCH_NOTE % (
                    spent_mask, self._switch_reason(e), next_mask)
                print("--> API %s: ключ %s исчерпан — перехожу на %s "
                      "(ключ %d из %d)"
                      % (self.describe(), spent_mask, next_mask,
                         pos + 2, len(candidates)))
                stream.reset()
                continue
            return self._finish_response(request, stream, res, messages, candidate)

    def _finish_response(self, request, stream, res, messages, used_key):
        prompt, model, provider, pid = request.prompt, request.model, request.provider, request.pid
        raw = res.get("text") or ""
        usage = res.get("usage")
        finish = res.get("finish_reason")
        self._log_result(res, raw, finish)

        if res.get("truncated"):
            # Проверяется РАНЬШЕ пустого ответа: пустота из-за обрыва — это
            # сбой связи, который надо повторить, а не «модель ничего не
            # сказала», о котором незачем сообщать пользователю как о факте.
            return self._incomplete_reply(
                prompt, raw,
                u"[Обрыв ответа]: «%s» закрыл соединение, не досказав ответ "
                u"(получено %d симв., маркера конца нет)."
                % (provider.get("name") or pid, len(raw)),
                retry_status=rate_limit.TRANSPORT)

        # ДОПИСЫВАНИЕ ОТВЕТА, УПЁРШЕГОСЯ В ЛИМИТ ВЫВОДА.
        #
        # Условия выхода из цикла важны все три:
        #   * raw пустой — продолжать нечего. Так бывает у «думающих» моделей,
        #     потративших весь лимит на размышления; им нужен не повтор, а
        #     другой лимит, и об этом скажет _empty_answer. Заодно пустое
        #     сообщение assistant отвергают некоторые провайдеры.
        #   * действие уже пришло ЦЕЛИКОМ — дописывать вредно, а не бесполезно:
        #     модель может прислать ВТОРОЙ блок действия, а по правилу «побеждает
        #     последний» он вытеснит уже готовый и, возможно, правильный.
        #   * лимит попыток — каждое дописывание отправляет весь вход заново.
        conts = 0
        while (finish == "length" and raw.strip()
               and conts < MAX_CONTINUATIONS
               and usable_action(raw) is None):
            conts += 1
            print("--> API %s: ответ упёрся в лимит вывода — прошу дописать "
                  "(%d/%d, уже %d симв.)"
                  % (self.describe(), conts, MAX_CONTINUATIONS, len(raw)))
            if stream.progress_cb is not None:
                stream.progress_cb({"phase": u"%s дописывает ответ (%d/%d)"
                                      % (model.split("/")[-1] or model,
                                         conts, MAX_CONTINUATIONS),
                             "chars": stream.chars,
                             "elapsed": int(time.time() - stream.started),
                             "stream": u"".join(stream.chunks)})
            try:
                more = self._stream(
                    request.base_url, used_key,
                    messages + [{"role": api_history.ROLE_ASSISTANT, "content": raw},
                                {"role": api_history.ROLE_USER, "content": _CONTINUE_PROMPT}],
                    request.max_tokens, stream.on_delta, request.cancel_cb)
            except oc.Cancelled:
                raise parser_base.ParserCancelled(u"Остановлено пользователем.")
            except oc.ApiError as e:
                # Дописать не вышло. Отдаём то, что уже есть, с честной
                # пометкой — это ровно прежнее поведение при finish=="length".
                # Статус повтора здесь НЕ выставляется намеренно: мы возвращаем
                # успешный (пусть и неполный) ответ, и повтор в main._reply его
                # бы просто выбросил.
                print("<-- API %s: дописать не удалось (%s) — отдаю то, что есть."
                      % (self.describe(), api_keys.redact(str(e))))
                break
            finally:
                stream.flush()
            piece = _trim_overlap(raw, more.get("text") or "")
            usage = _merge_usage(usage, more.get("usage"))
            if not piece.strip():
                # Модель ничего не добавила (обычно это «я уже всё сказал»).
                # Просить снова бессмысленно — только платить за вход.
                print("<-- API %s: дописывание ничего не добавило — прекращаю."
                      % self.describe())
                break
            raw += piece
            finish = more.get("finish_reason")
            if more.get("truncated"):
                # Обрыв связи на дописывании — тот же путь, что и обычный обрыв,
                # но спасать теперь есть из чего: накопленный текст целиком.
                return self._incomplete_reply(
                    prompt, raw,
                    u"[Обрыв ответа]: «%s» закрыл соединение, пока дописывал "
                    u"ответ (накоплено %d симв.)."
                    % (provider.get("name") or pid, len(raw)),
                    retry_status=rate_limit.TRANSPORT)
            self._log_result(more, raw, finish)

        if not raw.strip():
            return self._empty_answer(prompt, res, provider, usage)

        return self._reply_from_raw(prompt, raw, usage, finish,
                                    res.get("model") or model)

    def _stream_with_shrink(self, base_url, key, system_text, prompt, budget,
                            max_tokens, on_delta, cancel_cb, reset_stream, flush):
        """Запрос с усадкой истории. Возвращает (результат, отправленные messages).

        ЗАЧЕМ УСАДКА. Провайдер может ответить «контекст не влез» даже после
        нашей проверки окна: оценка токенов приблизительная (estimate_tokens), а
        один результат инструмента бывает очень большим. Раньше это был тупик с
        советом «начните новый чат» — то есть потеря всей переписки из-за одного
        длинного сообщения. Сжать историю и повторить не теряет ничего, кроме
        самых старых реплик, которые всё равно были бы вытеснены следующим ходом.

        Отдаёт messages наружу, потому что дописывание ответа обязано
        продолжать ТОТ ЖЕ разговор: собрать их заново значило бы, возможно,
        собрать с другим бюджетом и другой историей.

        flush вызывается в finally на КАЖДОЙ попытке: живая трансляция должна
        догнать реальность и когда ответ получен, и когда попытка сорвалась —
        иначе панель осталась бы с текстом, отставшим на такт троттлинга, а
        обрывок в сообщении об ошибке не совпал бы с показанным.

        Все ошибки, кроме исчерпания попыток сжатия, пробрасываются вызывающему:
        решение «сменить ключ или сдаться» принимается уровнем выше.
        """
        budget_now = budget
        shrinks = 0
        while True:
            messages = api_history.build_request_messages(
                self._base_dir, self.chat_id, system_text, prompt,
                budget_tokens=budget_now)
            try:
                return self._stream(base_url, key, messages, max_tokens,
                                    on_delta, cancel_cb), messages
            except oc.ContextTooLongError:
                smaller = int(budget_now * HISTORY_SHRINK_FACTOR)
                if shrinks >= MAX_HISTORY_SHRINKS or smaller < MIN_ANSWER_TOKENS:
                    # Сжимать больше нечего: дело не в истории, а в размере
                    # самого запроса. Пусть вызывающий объяснит это словами.
                    raise
                shrinks += 1
                budget_now = smaller
                reset_stream()
                print("--> API %s: контекст не влез — сжимаю историю до %d "
                      "токенов (попытка %d/%d)"
                      % (self.describe(), budget_now, shrinks, MAX_HISTORY_SHRINKS))
            finally:
                flush()

    def _switch_reason(self, e):
        """Короткая причина смены ключа для пометки в чате.

        Короткая намеренно: полный текст провайдера уже уходит в журнал, а в
        чате нужна причина, по которой видно, что делать дальше — пополнять
        баланс, ждать сброса квоты или менять ключ.
        """
        if isinstance(e, oc.PaymentRequiredError):
            return u"кредиты кончились"
        if isinstance(e, oc.AuthError):
            return u"ключ отклонён"
        if isinstance(e, oc.RateLimitError):
            return u"суточная квота" if getattr(e, "daily", False) else u"лимит запросов"
        return u"исчерпан"

    def _all_keys_spent_text(self, provider, spent):
        """Объяснение «ключи кончились» с перечислением, а не на слово.

        Каждый ключ назван маской и причиной: пользователь должен видеть, что
        именно случилось с каждым, — иначе непонятно, ждать ли сброса квоты,
        пополнять баланс или менять отозванный ключ. Про смену модели сказано
        отдельно: модель закреплена за чатом, и кнопка смены — единственный
        способ продолжить ЭТУ переписку.
        """
        name = provider.get("name") or self.provider_id
        lines = []
        now = time.time()
        for _idx, masked, reason, until in spent:
            when = u""
            if until > now:
                left = int(until - now)
                when = (u", можно пробовать через %d мин" % max(1, left // 60)
                        if left >= 60 else u", можно пробовать через %d с" % left)
            lines.append(u"  • %s — %s%s" % (masked, reason or u"исчерпан", when))
        return (u"[Ключи кончились]: у «%s» исчерпаны все ключи (%d):\n%s\n"
                u"Добавьте ещё один ключ в настройках, дождитесь сброса квоты "
                u"или продолжите этот чат на другой модели."
                % (name, len(spent), u"\n".join(lines)))

    def _stream(self, base_url, key, messages, max_tokens, on_delta, cancel_cb):
        """Один запрос к провайдеру. Выбор протокола — здесь, чтобы он не
        повторялся в каждом месте, откуда уходит запрос (первый вызов и
        дописывание обязаны идти одним и тем же путём)."""
        pid, model = self.provider_id, self.model
        transport = (anthropic_compat
                     if providers.transport_for(pid, model) == "anthropic" else oc)
        return transport.stream_chat(
            base_url, key, model, messages,
            max_tokens=max_tokens, temperature=self._temperature,
            extra_headers=providers.headers_for(pid),
            proxy=api_keys.proxy_url(),
            connect_timeout=providers.connect_timeout_for(pid),
            silence_timeout=self._silence_timeout,
            cancel_cb=cancel_cb, on_delta=on_delta)

    def _log_result(self, res, raw, finish):
        """Строка результата в журнал сервера. Длина берётся от НАКОПЛЕННОГО
        текста, а не от последнего ответа: при дописывании интересен общий
        размер, а не размер хвоста."""
        print("<-- API %s: %d симв., finish=%s, событий=%d, %.1f с%s"
              % (self.describe(), len(raw), finish, res.get("events") or 0,
                 res.get("elapsed") or 0.0,
                 u" (ОБРЫВ: поток кончился без маркера конца)"
                 if res.get("truncated") else u""))
        usage = res.get("usage")
        if usage:
            print("    токены: запрос %s, ответ %s"
                  % (usage.get("prompt_tokens"), usage.get("completion_tokens")))

    def _reply_from_raw(self, prompt, raw, usage, finish, model_name, note=u""):
        """Готовый ответ для main.py из сырого текста модели.

        Общий хвост двух путей: обычного успеха и спасения недополученного
        ответа. Общий он не ради экономии строк, а потому что спасённый ответ
        обязан выглядеть в чате КАК ОБЫЧНЫЙ — с той же заглушкой блока
        действия и той же строкой расхода токенов. Своя копия этого кода
        разошлась бы с оригиналом на первой же правке, и спасённый ответ стал
        бы отличаться мелочами, которые пользователь принял бы за поломку.

        История пишется ТОЛЬКО здесь и целой парой: если бы мы сохранили
        запрос при ошибке, память диалога разошлась бы с тем, что модель на
        самом деле видела.
        """
        try:
            saved = api_history.append_exchange(
                self._base_dir, self.chat_id,
                editor_context.user_prompt_without_context(runtime_debug.strip_status(prompt)), raw,
                user_kind=_guess_user_kind(prompt), usage=usage)
        except api_history.ApiHistoryError as e:
            print("[api_backend] %s" % e)
            saved = False

        action_raw, prose = split_action_block(raw)
        action, _ = parse_action(raw)
        # Порядок важен: сначала конвертация Markdown -> BBCode, и только потом
        # добавление служебных вставок. Они уже написаны на BBCode, и конвертер
        # экранировал бы их квадратные скобки, превратив теги в текст.
        display = md_to_bbcode.to_bbcode(strip_done_marker(prose))
        if action_raw is not None:
            display = display.rstrip() + ACTION_PLACEHOLDER
        if note:
            display += note
        # Смена ключа — на КАЖДОМ пути выхода, поэтому дописывается здесь и в
        # _fail, а не в семи местах по отдельности.
        display += self._switch_note
        if finish == "length":
            # По API это точный факт, а не догадка: модель упёрлась в лимит
            # вывода. В браузерном режиме это приходилось угадывать по
            # поломанному JSON.
            display += LENGTH_NOTE
        # Persistence failures must not discard an accepted answer or trigger a resend.
        if not saved:
            display += HISTORY_SAVE_WARNING
        else:
            try:
                totals = api_history.stats(self._base_dir, self.chat_id)["usage_total"]
            except api_history.ApiHistoryError as e:
                print("[api_backend] %s" % e)
                display += (u"\n[color=#c08040]История API сохранена, но повторное "
                            u"чтение не удалось. Итоговый расход токенов недоступен; "
                            u"проверьте хранилище истории.[/color]\n")
            else:
                display += usage_line(usage, totals)
        return {"text": display, "action": action, "raw": raw,
                "usage": usage, "finish_reason": finish,
                "model": model_name}

    # -- ошибки --

    def _fail(self, message, usage=None):
        """Честный текст в чат вместо исключения: пользователю нужно понятное
        объяснение, а не 500-я ошибка сервера."""
        print("<-- API %s: %s" % (self.describe(), message))
        return {"text": message + self._switch_note, "action": None, "raw": "",
                "usage": usage, "finish_reason": "error", "model": self.model}

    def _incomplete_reply(self, prompt, partial, message,
                          retry_status=None, retry_after=None):
        """Ответ пришёл не целиком: сначала пробуем спасти, иначе — повтор.

        ДВА ВХОДА, ОДНА ЛОГИКА. Сюда ведут исключение транспорта (соединение
        сбросили или оно замолчало) и поток, кончившийся без маркера конца
        (соединение закрыли аккуратно, но на середине). Для пользователя это
        одно и то же событие — ответ неполный, — и разное поведение в этих двух
        случаях было бы просто багом. Заодно сюда попадают ошибки, при которых
        повтор бессмыслен (неверный ключ, кончившиеся кредиты): спасение и им
        не мешает, а retry_status у них пустой, поэтому повтора не будет.
        """
        rescued = self._salvage_partial(prompt, partial)
        if rescued is not None:
            return rescued
        if retry_status:
            _note_rate_limit(retry_status, retry_after)
            # Обрывок дописываем в сообщение, а не показываем сразу: пока
            # повторы идут, main._reply этот текст выбрасывает, и мелькать в
            # чате он не будет. А если повторы кончатся — окажется, что ничего
            # из пришедшего не потеряно.
            message += partial_note(partial)
        return self._fail(message)

    def _empty_answer(self, prompt, res, provider, usage):
        """Модель не вернула текста. Три РАЗНЫХ диагноза, а не один.

        Раньше на все три случая было одно сообщение «попробуйте повторить или
        выберите другую модель», и в двух из трёх это был неверный совет:
        повторять вручную то, что обязан повторить сервер, и менять модель там,
        где надо менять запрос.
        """
        events = int(res.get("events") or 0)
        reasoning = res.get("reasoning") or ""
        finish = res.get("finish_reason")
        name = provider.get("name") or self.provider_id
        if events == 0:
            # Соединение открылось, статус 200, и ни одного события SSE. Это
            # сбой шлюза, а не ответ модели: повторять СТОИТ, и повторит это тот
            # же механизм, что и любой сетевой сбой, — сам, без участия
            # пользователя.
            return self._incomplete_reply(
                prompt, u"",
                u"[Пустой поток]: «%s» открыл соединение и не прислал ни одного "
                u"события. Похоже на сбой шлюза, а не на ответ модели." % name,
                retry_status=rate_limit.TRANSPORT)
        if reasoning.strip():
            # Ответ состоит ТОЛЬКО из размышлений: до самого ответа модель не
            # дошла. Повтор с тем же лимитом вывода даст ровно то же самое —
            # советовать его было бы обманом. Именно этот случай описан в
            # anthropic_compat._content_parts: Claude с включённым extended
            # thinking при коротком max_tokens отвечает одними «мыслями».
            return self._fail(
                u"[Ответ не дописан]: модель «%s» прислала только размышления "
                u"(%d симв.) и не начала сам ответ%s. Это «думающая» модель — "
                u"ей нужен лимит вывода больше текущего (%s). Создайте новый чат "
                u"на модели попроще или с большим окном: модель закреплена за "
                u"чатом и здесь её не сменить."
                % (self.model, len(reasoning),
                   u", упёршись в лимит вывода" if finish == "length" else u"",
                   finish or u"?"), usage=usage)
        # События были, размышлений нет, текста нет: модель действительно
        # ответила пустотой. Так ведут себя фильтры содержимого — им поможет не
        # повтор того же запроса, а другая формулировка.
        return self._fail(
            u"[Пустой ответ]: модель «%s» вернула ответ без текста (finish=%s). "
            u"Так отвечает фильтр содержимого — переформулируйте запрос или "
            u"выберите другую модель." % (self.model, finish or u"?"),
            usage=usage)

    def _salvage_partial(self, prompt, partial):
        """Ответ из обрывка, в котором действие УЖЕ пришло целиком, или None.

        ЗАЧЕМ. Блок ```agent_action модель присылает в конце ответа, поэтому
        обрыв связи чаще всего застаёт запрос уже с готовым действием на руках.
        Повторять такой запрос — платить за те же токены второй раз, чтобы
        получить то же самое; а выбрасывать обрывок (как было раньше) — терять
        готовую работу, которую пользователь только что видел в панели.

        Что считается целым — решает usable_action: только ЗАКРЫТЫЙ и
        разобравшийся блок. Обрыв посреди JSON доверия не заслуживает, и
        правильный путь для него это честный повтор, а не самоисцеление по
        заведомо рваному тексту.

        Расход токенов здесь не показывается: событие usage приходит в самом
        конце потока и до обрыва не дошло. Показать вместо него оценку значило
        бы выдать догадку за отчёт провайдера.
        """
        action = usable_action(partial)
        if action is None:
            return None
        print("<-- API %s: связь оборвалась, но блок действия (%s) пришёл "
              "целиком — спасаю ответ (%d симв.), повтор не нужен."
              % (self.describe(), action.get("action"), len(partial or "")))
        return self._reply_from_raw(prompt, partial, None, "interrupted",
                                    self.model, note=RESCUE_NOTE)

    def _handle_api_error(self, e, provider, prompt=u"", partial=u""):
        msg, retry_status, retry_after = describe_api_error(
            e, provider.get("name") or self.provider_id, self.model)
        # Спасение ПЕРЕД разбором вида ошибки и намеренно без оглядки на него:
        # раз действие пришло целиком, уже неважно, чем именно кончилось
        # соединение — повторять нечего.
        return self._incomplete_reply(prompt, partial, msg,
                                      retry_status, retry_after)
