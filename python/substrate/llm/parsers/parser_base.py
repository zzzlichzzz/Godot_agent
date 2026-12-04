# -*- coding: utf-8 -*-
"""Менеджер парсинга: общая логика для ВСЕХ сайтов-нейросетей.

BaseSiteParser реализует общий конвейер целиком:
    переключение на вкладку сайта -> вставка промпта -> отправка ->
    ожидание нового ответа (стабилизация длины + целостность JSON) ->
    извлечение текста/agent_action (+ «план Б») -> разбор JSON действия.

Наследники (ai_parser.AiStudioParser, deepseek_parser.DeepSeekParser, ...)
переопределяют только «где что лежит на странице»:
    count_answers, answer_len, answer_preview, answer_stream, is_generating,
    extract_answer, find_input, insert_input, submit
    (+ опционально before_submit / after_submit / extract_raw_fallback /
    get_live_activity).

Будущий универсальный автопарсер — это ещё один наследник, у которого эти
же методы работают по эвристикам/спец-маркерам, а не по известным селекторам.
"""
import json
import os
import random
import re
import sys
import time

from text_sanitize import sanitize_llm_text


# ---------------------------------------------------------------------------
# v86.8: сигнальный маркер конца ответа. Модель обязана (agent_prompts.py,
# правило 14) ставить отдельной строкой ===DONE=== в самом конце каждого своего
# сообщения. До 86.8 готовность ответа определялась ТОЛЬКО эвристикой по
# «тишине» (quiet_period/hard_quiet_period) — а это зависит от DOM/скорости
# конкретного сайта. С ===DONE=== парсер может завершить ожидание детерминированно,
# не дожидаясь тишины. Обратная совместимость: если маркера нет (старый чат,
# модель забыла, другой PROMPT_HASH) — работает только старая эвристика, как и раньше.
DONE_MARKER = "===DONE==="
_DONE_MARKER_RE = re.compile(r'\n?[ \t]*={2,}\s*DONE\s*={2,}[ \t]*$', re.IGNORECASE)


def _has_done_marker(text):
    """v86.8: есть ли в конце текста маркер завершения ответа. Смотрим только
    в хвост (дешево, и исключает случайные совпадения глубоко внутри кода/контента)."""
    if not text:
        return False
    tail = text.rstrip()[-64:]
    return bool(_DONE_MARKER_RE.search(tail))


def _strip_done_marker(text):
    """v86.8: убирает служебный маркер конца ответа из текста, который увидит
    пользователь. Абсолютно безопасно: если маркер не найден — возвращает текст без изменений."""
    if not text:
        return text
    stripped = text.rstrip()
    m = _DONE_MARKER_RE.search(stripped[-64:])
    if not m:
        return text
    cut = len(stripped) - 64 + m.start() if len(stripped) > 64 else m.start()
    return stripped[:cut].rstrip()


from selenium.common.exceptions import (
    JavascriptException,
    StaleElementReferenceException,
    WebDriverException,
)


# ---------------------------------------------------------------------------
# Общие утилиты (используются всеми парсерами)
# ---------------------------------------------------------------------------

class ParserCancelled(Exception):
    """Обработка запроса остановлена пользователем (кнопка «Стоп»)."""


def _safe_execute(driver, script, retries=5, delay=0.2, default=None):
    """Обёртка над driver.execute_script с защитой от Stale/JS-исключений —
    они возможны, если фреймворк сайта перерисовал DOM во время скрипта."""
    last_exc = None
    for _ in range(retries):
        try:
            return driver.execute_script(script)
        except (JavascriptException, StaleElementReferenceException, WebDriverException) as e:
            last_exc = e
            time.sleep(delay)
    print(f"[parser_base] execute_script не удался после {retries} попыток: {last_exc}")
    return default



# ---------------------------------------------------------------------------
# v86.14/v86.15: универсальный сборщик ПОЛНОГО текста ответа для сайтов,
# которые рендерят длинные код-блоки через Monaco-редактор (движок VS Code)
# с ВИРТУАЛИЗАЦИЕЙ строк: в DOM существуют только видимые на экране строки,
# причём в произвольном порядке (absolute-позиционирование по style.top),
# поэтому .innerText возвращает неполный и перемешанный текст. Первым таким
# сайтом оказался Qwen (см. v86.13 в README).
# Порядок попыток для каждого код-блока:
#   1) модель Monaco (monaco.editor.getModels() по data-uri) — работает, только
#      если сайт выставляет глобальный monaco (на реальном Qwen его НЕТ —
#      выяснено в v86.15 по повторному HTML от пользователя);
#   2) ПЕРЕХВАТ КНОПКИ Copy код-блока (v86.15): подменяем
#      navigator.clipboard.writeText/write и document.execCommand('copy') на
#      перехватчики и программно нажимаем кнопку Copy — сайт сам отдаёт
#      ПОЛНЫЙ текст блока из своего хранилища; текст ловится БЕЗ обращения
#      к реальному буферу обмена (не требует фокуса окна и разрешений,
#      буфер пользователя не портится); после чтения подмены снимаются;
#   3) аварийно: видимые .view-line, отсортированные по style.top (частично).
# Использование в парсере сайта:
#   js = build_composed_answer_js(<JS с функцией блоков>, '<имя функции>',
#                                 '<css-селектор код-блока>')
#   click_js = build_copy_click_js(<JS с функцией блоков>, '<имя функции>',
#                                  '<css-селектор код-блока>',
#                                  '<css-селектор кнопки Copy внутри блока>')
#   text = read_composed_answer(driver, js, '[my_parser]', copy_click_js=click_js)
_MONACO_HELPERS_JS = r"""
function __monacoValueByUri(pre) {
    try {
        var ed = pre.querySelector('.monaco-editor[data-uri]');
        if (!ed) return null;
        var uri = ed.getAttribute('data-uri') || '';
        var me = null;
        try { if (typeof monaco !== 'undefined' && monaco && monaco.editor) me = monaco.editor; } catch (e) {}
        if (!me && typeof window !== 'undefined' && window.monaco && window.monaco.editor) me = window.monaco.editor;
        if (!me || !me.getModels) return null;
        var models = me.getModels();
        for (var i = 0; i < models.length; i++) {
            try {
                if (String(models[i].uri) === uri) return models[i].getValue();
            } catch (e) {}
        }
    } catch (e) {}
    return null;
}
function __sortedVisibleCodeText(pre) {
    var rows = [];
    var lines = pre.querySelectorAll('.view-line');
    for (var i = 0; i < lines.length; i++) {
        var t = parseFloat((lines[i].style && lines[i].style.top) || '0');
        rows.push([isNaN(t) ? 0 : t, lines[i].textContent || '']);
    }
    if (!rows.length) return pre.innerText || '';
    rows.sort(function(a, b) { return a[0] - b[0]; });
    var out = [];
    for (var j = 0; j < rows.length; j++) out.push(rows[j][1]);
    return out.join('\n');
}
"""

_COMPOSED_ANSWER_TEMPLATE_JS = r"""
function __composedAnswer() {
    var b = __BLOCKS_FN__();
    if (!b.length) return {text: '', partialCode: false, monacoUsed: false, codeBlocks: 0,
                           missing: [], fallbacks: {}, monacoGlobal: false};
    var mg = false;
    try { mg = (typeof monaco !== 'undefined' && !!monaco) || !!(window && window.monaco); } catch (e) {}
    var root = b[b.length - 1];
    var pres = root.querySelectorAll('__CODE_SEL__');
    if (!pres.length) return {text: root.innerText || '', partialCode: false, monacoUsed: false,
                              codeBlocks: 0, missing: [], fallbacks: {}, monacoGlobal: mg};
    var preList = Array.prototype.slice.call(pres);
    var state = {monaco: false, missing: [], fallbacks: {}};
    function textOf(node) {
        if (node.nodeType === 3) return node.textContent || '';
        if (node.nodeType !== 1) return '';
        if (node.matches && node.matches('__CODE_SEL__')) {
            var idx = preList.indexOf(node);
            var val = __monacoValueByUri(node);
            if (val !== null && val !== undefined) { state.monaco = true; return val; }
            state.missing.push(idx);
            state.fallbacks[idx] = __sortedVisibleCodeText(node);
            return '\uE000CODE_BLOCK_' + idx + '\uE000';
        }
        if (node.querySelector && node.querySelector('__CODE_SEL__')) {
            var parts = [];
            for (var i = 0; i < node.childNodes.length; i++) parts.push(textOf(node.childNodes[i]));
            return parts.join('\n');
        }
        return (node.innerText !== undefined ? node.innerText : (node.textContent || ''));
    }
    var parts = [];
    for (var i = 0; i < root.childNodes.length; i++) {
        var piece = textOf(root.childNodes[i]);
        if (piece && piece.trim()) parts.push(piece);
    }
    return {text: parts.join('\n'), partialCode: state.missing.length > 0,
            monacoUsed: state.monaco, codeBlocks: preList.length,
            missing: state.missing, fallbacks: state.fallbacks, monacoGlobal: mg};
}
"""

# Скрипт «взвести перехват и нажать Copy у блока N». Токен __CB_IDX__
# подставляется в read_composed_answer номером блока (execute_script без
# аргументов — чтобы не менять _safe_execute).
_COPY_CLICK_TEMPLATE_JS = r"""
var __cbIdx = __CB_IDX__;
var b = __BLOCKS_FN__();
if (!b.length) return false;
var root = b[b.length - 1];
var pres = root.querySelectorAll('__CODE_SEL__');
if (__cbIdx < 0 || __cbIdx >= pres.length) return false;
var btn = pres[__cbIdx].querySelector('__COPY_BTN_SEL__');
if (!btn) return false;
if (!window.__aiCopyIntercept) {
    var st = {captured: null, origWriteText: null, origWrite: null, origExec: document.execCommand};
    try {
        if (navigator.clipboard) {
            st.origWriteText = navigator.clipboard.writeText;
            st.origWrite = navigator.clipboard.write;
            navigator.clipboard.writeText = function (t) { st.captured = String(t); return Promise.resolve(); };
            navigator.clipboard.write = function (items) {
                try {
                    for (var i = 0; i < items.length; i++) {
                        var it = items[i];
                        if (it && it.getType) {
                            it.getType('text/plain').then(function (blob) {
                                return blob.text();
                            }).then(function (t) {
                                if (t) st.captured = String(t);
                            }).catch(function () {});
                        }
                    }
                } catch (e) {}
                return Promise.resolve();
            };
        }
    } catch (e) {}
    try {
        document.execCommand = function (cmd) {
            if (String(cmd).toLowerCase() === 'copy') {
                try {
                    var ae = document.activeElement;
                    var t = null;
                    if (ae && (ae.tagName === 'TEXTAREA' || ae.tagName === 'INPUT')) {
                        t = ae.value || '';
                        if (typeof ae.selectionStart === 'number' &&
                                ae.selectionEnd > ae.selectionStart) {
                            t = t.substring(ae.selectionStart, ae.selectionEnd);
                        }
                    } else {
                        var sel = document.getSelection();
                        t = sel ? String(sel) : null;
                    }
                    if (t) st.captured = String(t);
                } catch (e) {}
                return true;
            }
            return st.origExec.apply(document, arguments);
        };
    } catch (e) {}
    window.__aiCopyIntercept = st;
}
window.__aiCopyIntercept.captured = null;
btn.click();
return true;
"""

_COPY_CAPTURE_READ_JS = (
    "var st = window.__aiCopyIntercept;"
    " if (!st) { return null; }"
    " return st.captured;")

_COPY_INTERCEPT_RESTORE_JS = (
    "var st = window.__aiCopyIntercept;"
    " if (!st) { return true; }"
    " try { if (st.origWriteText) navigator.clipboard.writeText = st.origWriteText; } catch (e) {}"
    " try { if (st.origWrite) navigator.clipboard.write = st.origWrite; } catch (e) {}"
    " try { document.execCommand = st.origExec; } catch (e) {}"
    " window.__aiCopyIntercept = null;"
    " return true;")


def build_composed_answer_js(blocks_js, blocks_fn, code_block_selector):
    """Собирает готовый JS для чтения ПОЛНОГО текста последнего ответа (v86.14).

    blocks_js  — JS с определением функции, возвращающей список корневых
                 элементов ответов модели (сайт-специфично);
    blocks_fn  — имя этой функции, например '__qwenBlocks';
    code_block_selector — css-селектор контейнера код-блока, например
                 'pre.qwen-markdown-code' (сайт-специфично).
    """
    js = _COMPOSED_ANSWER_TEMPLATE_JS.replace('__BLOCKS_FN__', blocks_fn)
    js = js.replace('__CODE_SEL__', code_block_selector)
    return blocks_js + _MONACO_HELPERS_JS + js + "return __composedAnswer();"


def build_copy_click_js(blocks_js, blocks_fn, code_block_selector, copy_button_selector):
    """Собирает JS «перехватить буфер и нажать Copy у блока №__CB_IDX__» (v86.15).

    copy_button_selector — css-селектор кнопки Copy ВНУТРИ код-блока.
    Перед выполнением подставь номер блока: js.replace('__CB_IDX__', str(i)).
    После чтения результата выполни _COPY_INTERCEPT_RESTORE_JS.
    """
    js = _COPY_CLICK_TEMPLATE_JS.replace('__BLOCKS_FN__', blocks_fn)
    js = js.replace('__CODE_SEL__', code_block_selector)
    js = js.replace('__COPY_BTN_SEL__', copy_button_selector)
    return blocks_js + js


# v86.16: проверка ПОЛНОТЫ ответа с действием: у всех меток *_ref из JSON
# должны быть ЗАВЕРШЁННЫЕ тела ===МЕТКА===...===END_МЕТКА=== в том же тексте.
# Непустой результат обычно означает, что ответ ещё дописывается (JSON плана
# генерируется РАНЬШЕ тел файлов) — парсеру сайта стоит подождать и
# перечитать ответ, прежде чем отдавать его на разбор.
_REF_LABEL_RE = re.compile(
    r'"(?:content_ref|search_ref|replace_ref)"\s*:\s*"([A-Za-z0-9_\-]+)"')


def missing_ref_bodies(action_raw, text):
    """Список меток *_ref из JSON действия, для которых в тексте нет
    завершённого тела (нет маркера ===END_МЕТКА===). Пустой список —
    ответ полон (или меток нет вовсе)."""
    if not action_raw or not text:
        return []
    out = []
    seen = set()
    for label in _REF_LABEL_RE.findall(action_raw):
        if label in seen:
            continue
        seen.add(label)
        if ("===END_%s===" % label) not in text:
            out.append(label)
    return out


def answer_transfer_incomplete(action_raw, text):
    """v86.19 (база для ВСЕХ парсеров): возвращает список «чего ещё не хватает»
    в снятом тексте ответа, если передача, судя по всему, не завершена:
    - метки *_ref из JSON, для которых нет ===END_МЕТКА=== (см. missing_ref_bodies);
    - '===DONE===', если JSON ссылается на метки, а завершающего маркера нет.
    Пустой список — текст можно отдавать в разбор."""
    missing = missing_ref_bodies(action_raw, text)
    if missing:
        return missing
    if action_raw and text and _REF_LABEL_RE.search(action_raw) and "===DONE===" not in text:
        return ["===DONE==="]
    return []


def score_answer_variant(full_text):
    """Structural fitness of an alternative answer for the Godot agent.

    This deliberately does not attempt semantic judging. It rewards complete,
    parseable agent protocol output and penalizes malformed/truncated actions.
    Site parsers can use the stable tuple to choose between parallel variants;
    equal variants keep their original order.
    """
    text = (full_text or "").strip()
    prose, action_raw = split_net_text_and_action(text)
    has_action = bool(action_raw)
    valid_action = False
    complete = True
    if action_raw:
        parsed, error = parse_action_json(action_raw)
        valid_action = not error and isinstance(parsed, dict) and bool(parsed.get("action"))
        complete = not answer_transfer_incomplete(action_raw, text)
    malformed_protocol = ("```agent_action" in text and not has_action)
    done = DONE_MARKER in text
    # Tuple ordering: protocol safety first, then task usefulness and detail.
    return (
        0 if malformed_protocol else 1,
        1 if complete else 0,
        1 if valid_action else 0,
        1 if has_action else 0,
        1 if done else 0,
        min(len(prose or ""), 100000),
        min(len(text), 200000),
    )


def select_best_answer_variant(variants):
    """Return (key, text, score) for the best ordered (key, text) variant."""
    best = None
    for key, text in variants:
        score = score_answer_variant(text)
        if best is None or score > best[2]:
            best = (key, text, score)
    return best


# v86.27 (база для ВСЕХ парсеров): проверка полноты по высоте DOM-блока.
# answer_transfer_incomplete ловит обрезание только через метки *_ref и
# ===DONE===. Обычный текстовый ответ без action таких меток не имеет, и
# если сайт виртуализирует/обрезает innerText, двойное чтение дважды подряд
# совпадёт с одинаково ОБРЕЗАННЫМ текстом и будет принят за устоявшийся.
# Сайт-парсер, если умеет, измеряет высоту блока ответа в px (blockHeight) —
# сравниваем её с числом строк снятого текста: если высота явно намекает на
# большее число строк, чем есть в тексте — похоже на обрезание, стоит
# подождать и перечитать. blockHeight <= 0 или отсутствует — данных нет,
# считаем ответ полным (проверка только дополняет остальные, не заменяет).
PX_PER_LINE_DEFAULT = 20.0


def height_says_incomplete(text, block_height_px, px_per_line=PX_PER_LINE_DEFAULT,
                           min_gap_lines=3.0, tolerance=1.25):
    """True, если высота блока (px) заметно больше, чем объясняет число
    строк в тексте — вероятный признак того, что часть ответа не попала в
    снятый текст (виртуализация/обрезание), хотя текст «устоялся»."""
    if not block_height_px or block_height_px <= 0:
        return False
    try:
        height_px = float(block_height_px)
    except (TypeError, ValueError):
        return False
    actual_lines = text.count("\n") + 1 if text else 0
    expected_lines = height_px / float(px_per_line or PX_PER_LINE_DEFAULT)
    return expected_lines > (actual_lines * tolerance) + min_gap_lines


def read_composed_answer(driver, composed_js, log_tag="[parser_base]", copy_click_js=None):
    """Выполняет JS от build_composed_answer_js; возвращает текст ('' при неудаче).

    Если для каких-то код-блоков модель Monaco недоступна, а copy_click_js задан —
    добирает их полный текст перехватом кнопки Copy (v86.15).

    v86.17: результат перехвата КЭШИРУЕТСЯ (на объекте driver) по «отпечатку»
    блока (число блоков + отсортированный видимый текст). Сторожевой таймер
    ожидания перечитывает последний ответ каждые ~20 с, и без кэша КАЖДОЕ
    перечитывание нажимало Copy у всех код-блоков уже завершённого сообщения —
    сайт спамил подсказкой «скопировать текст», пока модель думала над новым
    ответом. Теперь повторный клик выполняется только если блок реально
    изменился (например, идёт генерация нового ответа)."""
    res = _safe_execute(driver, composed_js, default=None)
    if not isinstance(res, dict) or not isinstance(res.get("text"), str):
        return ""
    text = res.get("text") or ""
    missing = res.get("missing") or []
    fallbacks = res.get("fallbacks") or {}
    try:
        n_code = int(res.get("codeBlocks") or 0)
    except Exception:
        n_code = 0
    if n_code and res.get("monacoUsed"):
        print("%s блок(и) кода прочитаны целиком из модели Monaco-редактора (v86.14)." % log_tag)
    cache = getattr(driver, "_ai_copy_block_cache", None)
    if cache is None:
        cache = {}
        try:
            setattr(driver, "_ai_copy_block_cache", cache)
        except Exception:
            pass
    used_copy = 0
    used_cache = 0
    clicked_any = False
    for idx in missing:
        placeholder = "\ue000CODE_BLOCK_%d\ue000" % int(idx)
        fb = fallbacks.get(str(idx)) or fallbacks.get(idx) or ""
        sig = (n_code, fb)
        captured = None
        cached = cache.get(int(idx))
        if cached and cached[0] == sig and cached[1]:
            captured = cached[1]
            used_cache += 1
        elif copy_click_js:
            if not clicked_any:
                print("%s глобальный monaco недоступен (monacoGlobal=%s) — читаю код-блок(и) "
                      "через перехват кнопки Copy (v86.15)."
                      % (log_tag, res.get("monacoGlobal")))
            clicked_any = True
            armed = _safe_execute(
                driver, copy_click_js.replace("__CB_IDX__", str(int(idx))), default=False)
            if armed:
                for _ in range(6):
                    time.sleep(0.25)
                    got = _safe_execute(driver, _COPY_CAPTURE_READ_JS, default=None)
                    if isinstance(got, str) and got.strip():
                        captured = got
                        break
            if captured is not None:
                cache[int(idx)] = (sig, captured)
                used_copy += 1
        if captured is not None:
            text = text.replace(placeholder, captured)
        else:
            text = text.replace(placeholder, fb)
            print("%s ВНИМАНИЕ: код-блок #%s: Monaco недоступен и перехват кнопки Copy "
                  "не сработал — использована только видимая часть, разбор действия "
                  "может не удаться (v86.15)." % (log_tag, idx))
    if clicked_any:
        _safe_execute(driver, _COPY_INTERCEPT_RESTORE_JS, default=None)
    if used_copy:
        print("%s %d код-блок(ов) прочитаны целиком перехватом кнопки Copy (v86.15)."
              % (log_tag, used_copy))
    if used_cache:
        print("%s %d код-блок(ов) взяты из кэша без повторного нажатия Copy (v86.17)."
              % (log_tag, used_cache))
    return text


def read_answer_stable(driver, composed_js, log_tag="[parser_base]", copy_click_js=None,
                       attempts=4, delay=2.0):
    """v86.19 (база для ВСЕХ парсеров): «двойное чтение» — текст принимается,
    только когда два чтения подряд совпали (страница устоялась). Режет гонки
    с генерацией/дорисовкой, которые не поймал детектор окончания. Кэш
    перехвата Copy (v86.17) делает повторные чтения дешёвыми: без изменений —
    без кликов. Если текст так и не устоялся за attempts перечитываний —
    возвращается последний вариант (дальше сработают проверки полноты
    answer_transfer_incomplete и самоисцеление)."""
    prev = read_composed_answer(driver, composed_js, log_tag, copy_click_js=copy_click_js)
    for i in range(attempts):
        time.sleep(delay)
        cur = read_composed_answer(driver, composed_js, log_tag, copy_click_js=copy_click_js)
        if cur == prev:
            return cur
        print(u"%s текст ответа изменился между чтениями — перечитываю (%d/%d, v86.19)…"
              % (log_tag, i + 1, attempts))
        prev = cur
    print(u"%s текст не устоялся за %d перечитываний — беру последний вариант (v86.19)."
          % (log_tag, attempts))
    return prev


# v88.2: тот же сплит, что kimi_parser.split_text_and_action — отделяет
# ПОСЛЕДНИЙ блок ```agent_action и убирает ===DONE===. Нужен здесь,
# потому что сетевой текст — готовый markdown с оградой, а тела меток
# решатель _resolve_content_refs ищет ИМЕННО внутри actionRaw.
_NET_AGENT_ACTION_FENCE_RE = re.compile(r"```agent_action\s*\n(.*?)\n?```", re.DOTALL)
_NET_DONE_MARKER_RE = re.compile(r"={2,}\s*DONE\s*={2,}", re.IGNORECASE)


def _try_merge_multi_action_blocks(raw_blocks):
    """v88.13: пытается собрать НЕСКОЛЬКО самостоятельных JSON-блоков
    действий (каждый — отдельный ```agent_action, как их иногда шлёт qwen
    вместо ОДНОГО action=plan с "steps") в один синтетический план.

    Реальный случай из лога пользователя: модель прислала подряд ТРИ
    отдельных ```agent_action блока (patch_file x3) в одном ответе — но
    выживал только ОДИН (последний в сетевом пути, первый в DOM-пути),
    остальные два патча молча терялись, хотя чат показывал их как
    «написанные». Возвращает JSON-строку {"action":"plan","steps":[...]}
    или None, если блоков меньше двух или хотя бы один НЕ разобрался как
    самостоятельное действие — тогда вызывающий код обязан вести себя как
    раньше (не плодим ложные склейки на всяком постороннем JSON в тексте)."""
    if not raw_blocks or len(raw_blocks) < 2:
        return None
    steps = []
    for block in raw_blocks:
        obj, err = parse_action_json(block)
        if err or not isinstance(obj, dict) or not obj.get("action"):
            return None
        if obj.get("action") == "plan":
            return None
        steps.append(obj)
    try:
        return json.dumps({"action": "plan", "steps": steps, "total": len(steps)}, ensure_ascii=False)
    except Exception:
        return None


def split_net_text_and_action(full_text, allow_external_ref_tail=True):
    """v88.2: делит полный сетевой текст на (проза, action_raw|None):
    отделяет ограду(ы) ```agent_action (внутри — JSON и тела ===МЕТОК===)
    и стирает маркер ===DONE=== из прозы.

    v88.13: раньше при НЕСКОЛЬКИХ отдельных ```agent_action блоках в одном
    ответе (см. _try_merge_multi_action_blocks) побеждал ТОЛЬКО ПОСЛЕДНИЙ
    блок — все предыдущие действия молча терялись. Теперь если КАЖДЫЙ
    найденный блок разбирается как самостоятельное действие, все они
    собираются в один синтетический план и проходят через штатное
    пошаговое подтверждение плана. Если слияние не удалось — прежнее
    поведение (последний блок) как подстраховка."""
    if not full_text:
        return full_text, None
    text = full_text
    action_raw = None
    matches = list(_NET_AGENT_ACTION_FENCE_RE.finditer(text))
    if matches:
        merged = _try_merge_multi_action_blocks([m.group(1) for m in matches]) if len(matches) > 1 else None
        if merged is not None:
            action_raw = merged
            out = []
            last_end = 0
            for m in matches:
                out.append(text[last_end:m.start()])
                last_end = m.end()
            out.append(text[last_end:])
            text = "".join(out)
            print(u"[parser_base] обнаружено %d отдельных agent_action-блоков — собраны в один план из %d шаг(ов) (v88.13)."
                  % (len(matches), len(matches)))
        else:
            m = matches[-1]
            action_raw = m.group(1)
            text = text[:m.start()] + text[m.end():]
        # Some legacy renderers close the agent_action fence immediately after
        # JSON and leave ===LABEL=== bodies in surrounding markdown. Preserve
        # that behavior only for callers that explicitly allow external tails;
        # browser DOM projections must not be treated as exact file content.
        if allow_external_ref_tail:
            missing_local = missing_ref_bodies(action_raw, action_raw)
            if (missing_local
                    and not missing_ref_bodies(action_raw, full_text)):
                action_raw = action_raw + "\n" + full_text
    text = _NET_DONE_MARKER_RE.sub("", text).strip()
    return text, action_raw


def extract_answer_settled(driver, extract_fn, is_generating_fn=None,
                           log_tag=u"[parser_base]", attempts=4, delay=2.0,
                           max_wait=240.0, post_gen_tries=8, poll=2.5,
                           net_fallback_fn=None,
                           allow_external_ref_tail=False):
    """v86.23: универсальное «устоявшееся» извлечение ответа для
    парсеров с одношаговым чтением (DeepSeek, AI Studio) — те же
    гарантии, что qwen получил в v86.19, без композитного чтения:
    1) двойное чтение: результат принимается, только когда text двух
       чтений подряд совпал (режем гонку с ещё идущей генерацией);
    2) ожидание докачки: пока answer_transfer_incomplete(actionRaw, text)
       возвращает недостающее (тела меток, ===DONE===) и генерация ещё
       идёт (либо не исчерпан бюджет post_gen_tries после её конца),
       ждём и перечитываем. По исчерпании бюджета/времени отдаём как
       есть — дальше сработают терпимый разбор (v86.18) и автодосыл
       (v86.22).
    extract_fn(driver) -> dict с ключами text/actionRaw."""
    result = extract_fn(driver) or {}
    prev_text = result.get("text") or u""
    total = max(1, int(attempts))
    for i in range(1, total):
        time.sleep(delay)
        nxt = extract_fn(driver) or {}
        nxt_text = nxt.get("text") or u""
        if nxt_text == prev_text:
            result = nxt
            break
        print(u"%s текст ответа изменился между чтениями — перечитываю (%d/%d, v86.23)…"
              % (log_tag, i, total - 1))
        prev_text = nxt_text
        result = nxt
    start = time.time()
    tries_after_gen = 0
    while True:
        raw = result.get("actionRaw")
        text = result.get("text") or u""
        missing = answer_transfer_incomplete(raw, text)
        # v86.27: доп. проверка по высоте блока — только если меток хватает
        # и сайт-парсер отдал blockHeight в extract_fn.
        height_short = (not missing) and height_says_incomplete(text, result.get("blockHeight"))
        if not missing and not height_short:
            return result
        still = bool(is_generating_fn(driver)) if is_generating_fn else False
        if not still:
            # v88.0: если есть сетевой фолбэк и DOM неполный — сразу
            # подставляем текст из сети (не ждём 8 циклов × 2.5с).
            #
            # v105: спрашиваем сеть ТАКЖЕ когда DOM пуст/обрезан по ВЫСОТЕ блока
            # (height_short), а не только когда не хватает тел меток (missing).
            # Раньше калитка открывалась лишь по missing — и самый частый случай
            # «блок ответа в DOM есть, а текста в нём нет» (SPA придержал рендер
            # в свёрнутом окне) до сети не доходил ВООБЩЕ, хотя полный ответ уже
            # лежал в сетевом мониторе рядом. В логах это выглядело так:
            # «высота блока (100px) больше, чем объясняет текст (0 строк)» —
            # и ожидание молча выгорало до конца бюджета.
            if (missing or height_short) and net_fallback_fn is not None:
                net_text = u""
                try:
                    net_text = net_fallback_fn() or u""
                except Exception:
                    pass
                if net_text and len(net_text) > len(text):
                    # v88.2: режем сетевой текст правильно: проза — в text,
                    # ВЕСЬ блок agent_action (JSON + тела ===МЕТОК===) — в
                    # actionRaw, иначе решатель меток не найдёт тела и
                    # действие пропадёт («действие: нет»).
                    net_body, net_raw = split_net_text_and_action(
                        net_text, allow_external_ref_tail=allow_external_ref_tail)
                    if (allow_external_ref_tail and net_raw is not None
                            and missing_ref_bodies(net_raw, net_raw)):
                        # тела меток оказались вне ограды — отдаём весь текст,
                        # терпимый разбор сам вытащит JSON и найдёт тела рядом.
                        net_raw = net_text
                    if allow_external_ref_tail and net_raw is None and u'"action"' in net_text:
                        # ограды нет вовсе (сайт отдал без ```): весь текст как raw.
                        net_raw = net_text
                    elif net_raw is None:
                        # Keep a dedicated DOM proposal if network text had no
                        # fenced action; do not promote surrounding prose to raw.
                        net_raw = result.get("actionRaw")
                    check_raw = net_raw if net_raw is not None else result.get("actionRaw")
                    net_missing = answer_transfer_incomplete(check_raw, net_text)
                    if not net_missing or len(net_missing) < len(missing):
                        # height_short и missing взаимно исключают друг друга
                        # (см. вычисление height_short выше) — печатаем то,
                        # что реально сработало.
                        _why = (u"пустой/обрезанный DOM по высоте блока (%.0fpx)"
                                % float(result.get("blockHeight") or 0)) if height_short \
                            else (u"не хватало: " + u", ".join(missing))
                        print(u"%s сетевой фолбэк решил проблему докачки (причина: %s; DOM=%d симв. → сеть=%d симв., действие выделено=%s, осталось меток: %s, v105)."
                              % (log_tag, _why, len(text), len(net_text),
                                 u"да" if net_raw is not None else u"нет",
                                 u", ".join(net_missing) if net_missing else u"нет"))
                        result = dict(result)
                        result["text"] = net_body
                        result["actionRaw"] = net_raw
                        return result
            tries_after_gen += 1
            if tries_after_gen > post_gen_tries:
                if missing:
                    print(u"%s передача так и не завершилась (не хватает: %s) — отдаю как есть, дальше решит самоисцеление (v86.23)."
                          % (log_tag, u", ".join(missing)))
                else:
                    print(u"%s высота блока ответа (%.0fpx) заметно больше, чем объясняет полученный текст (%d строк(и)) — похоже на обрезание, но бюджет ожидания исчерпан, отдаю как есть (v86.27)."
                          % (log_tag, float(result.get("blockHeight") or 0),
                             (text.count("\n") + 1) if text else 0))
                return result
        if time.time() - start > max_wait:
            print(u"%s превышено время ожидания докачки (%.0f с) — отдаю как есть (v86.23)."
                  % (log_tag, max_wait))
            return result
        if missing:
            print(u"%s ответ ещё не докачан: не хватает %s — жду и перечитываю (генерация идёт=%s, v86.23)…"
                  % (log_tag, u", ".join(missing), u"да" if still else u"нет"))
        else:
            print(u"%s текст устоялся, но высота блока (%.0fpx) намекает на больше текста, чем распознано (%d строк(и)) — жду и перечитываю (генерация идёт=%s, v86.27)…"
                  % (log_tag, float(result.get("blockHeight") or 0),
                     (text.count("\n") + 1) if text else 0,
                     u"да" if still else u"нет"))
        time.sleep(poll)
        result = extract_fn(driver) or {}


def _escape_bbcode_py(text: str) -> str:
    """[ и ] -> [lb]/[rb], чтобы сырой текст не ломал BBCode в панели."""
    return text.replace('[', '[lb]').replace(']', '[rb]')


# ---------------------------------------------------------------------------
# Разбор JSON из agent_action (общий для всех сайтов)
# ---------------------------------------------------------------------------

def _strip_code_fences(raw: str) -> str:
    raw = raw.strip()
    raw = re.sub(r'^```[a-zA-Z_]*\s*', '', raw)
    raw = re.sub(r'```\s*$', '', raw)
    return raw.strip()


def _extract_json_object(raw: str) -> str:
    """Вырезает подстроку от первой '{' до последней '}'."""
    start = raw.find('{')
    end = raw.rfind('}')
    if start == -1 or end == -1 or end < start:
        return raw
    return raw[start:end + 1]


def _extract_first_json_object(raw: str) -> str:
    """v86.7: вырезает ПЕРВЫЙ сбалансированный JSON-объект (учитывая строки
    и экранирование). _extract_json_object режет от первой '{' до ПОСЛЕДНЕЙ
    '}' — если после действия в ответе шёл ещё текст с '}' («Готово :}»),
    в кандидат попадал мусор. ОБЕ версии остаются кандидатами разбора: при
    битом экранировании кавычек баланс может закрыться раньше времени, и
    тогда честнее жадный вырез + починки кавычек."""
    start = raw.find('{')
    if start == -1:
        return raw
    depth = 0
    in_string = False
    escape = False
    for j in range(start, len(raw)):
        ch = raw[j]
        if in_string:
            if escape:
                escape = False
            elif ch == '\\':
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return raw[start:j + 1]
    return _extract_json_object(raw)


def _escape_raw_newlines_in_strings(raw: str) -> str:
    """Экранирует "голые" переносы строк внутри JSON-строк."""
    out = []
    in_string = False
    escape = False
    for ch in raw:
        if in_string:
            if escape:
                out.append(ch)
                escape = False
                continue
            if ch == '\\':
                out.append(ch)
                escape = True
                continue
            if ch == '"':
                in_string = False
                out.append(ch)
                continue
            if ch == '\n':
                out.append('\\n')
                continue
            if ch == '\r':
                out.append('\\r')
                continue
            if ch == '\t':
                out.append('\\t')
                continue
            out.append(ch)
        else:
            if ch == '"':
                in_string = True
            out.append(ch)
    return ''.join(out)


def _remove_trailing_commas(raw: str) -> str:
    return re.sub(r',(\s*[}\]])', r'\1', raw)


# v86.7: образец `"знач"  "ключ": ...` — модель забыла запятую между полями.
_MISSING_COMMA_KEY_RE = re.compile(r'"(?:[^"\\\n]|\\.){0,64}"\s*:')


def _repair_unescaped_inner_quotes(raw: str) -> str:
    """Достраивает недостающее экранирование '"' внутри строковых значений JSON.

    Модель иногда присылает НЕсогласованное экранирование кавычек внутри
    длинного строкового значения — типичный случай — .tscn-контент в поле
    "content"/"replace", где рядом оказываются id=\\"1_player\\" (кавычки
    экранированы) и id="2_icon" (не экранированы) в ОДНОЙ JSON-строке.
    Обычный json.loads() принимает первую неэкранированную кавычку за конец
    строки и обрывает разбор посреди значения — весь блок agent_action
    считается битым, хотя реально повреждён только один шаг.

    Эвристика: пока мы внутри JSON-строки и встречаем '"', смотрим на
    следующий (после пробелов/переносов) символ. Если это ',', '}', ':'
    или конец текста — кавычка действительно ЗАКРЫВАЕТ строку (обычная
    граница JSON: конец значения перед следующим полем/концом объекта).
    Иначе — это НЕэкранированная кавычка ВНУТРИ значения; достраиваем перед
    ней '\\' и продолжаем читать строку дальше.

    ВАЖНО: ']' сознательно НЕ входит в список "разрешающих" границ — иначе
    ломается на .tscn-синтаксисе с квадратными скобками (PackedStringArray,
    Vector2 в массивах и т.п. внутри самого текста .tscn): там ']' очень
    часто идёт сразу после закрывающей кавычки атрибута ВНУТРИ содержимого
    файла, а не как разделитель JSON-массива шагов — раньше это приводило к
    ложному обрыву строки на первом же .tscn-массиве. Это была найдена и
    исправлена ошибка при разработке этой функции.
    """
    if not raw:
        return raw
    out = []
    in_string = False
    escape = False
    n = len(raw)
    i = 0
    while i < n:
        ch = raw[i]
        if not in_string:
            out.append(ch)
            if ch == '"':
                in_string = True
            i += 1
            continue
        if escape:
            out.append(ch)
            escape = False
            i += 1
            continue
        if ch == '\\':
            out.append(ch)
            escape = True
            i += 1
            continue
        if ch == '"':
            j = i + 1
            while j < n and raw[j] in ' \t\r\n':
                j += 1
            nxt = raw[j] if j < n else ''
            if nxt == '' or nxt in ',}:':
                out.append(ch)
                in_string = False
                i += 1
                continue
            # v86.7: пропущенная запятая между полями: `"знач" "ключ": ...` —
            # следующий непробельный символ — кавычка, за которой ключ с ':'.
            # Раньше кавычка ключа ошибочно экранировалась и два поля
            # склеивались в одно значение. Закрываем строку и достраиваем ','.
            if nxt == '"' and _MISSING_COMMA_KEY_RE.match(raw, j):
                out.append('",')
                in_string = False
                i += 1
                continue
            out.append('\\"')
            i += 1
            continue
        out.append(ch)
        i += 1
    return ''.join(out)


_PARSE_STATS = {"ok_first": 0, "ok_repaired": 0, "ok_json_repair": 0, "fail": 0, "ref_missing": 0}


def get_parse_stats():
    """v86.7: счётчики разбора agent_action за жизнь процесса: сразу /
    с починкой / только json_repair / провал. По ним видно, что реально
    хрупко в бою, а не в теории."""
    return dict(_PARSE_STATS)


_CORPUS_MAX_FILES = 200


def _corpus_dir():
    """v86.7: папка «золотого корпуса» — сырые ответы, которые разобрать не
    удалось. По умолчанию parser_corpus рядом с сервером; путь можно
    переопределить переменной окружения GODOT_AGENT_CORPUS_DIR."""
    base = os.environ.get("GODOT_AGENT_CORPUS_DIR")
    if base:
        return base
    try:
        root = os.path.dirname(os.path.abspath(sys.argv[0]))
    except Exception:
        root = "."
    return os.path.join(root, "parser_corpus")


def _save_corpus_sample(raw, error):
    """v86.7: сохраняет неразобранный ответ в золотой корпус — selfcheck
    (РАЗДЕЛ 26) прогоняет корпус через parse_action_json, так каждый боевой
    сбой навсегда становится регресс-тестом. Ошибки глотаются: сбор корпуса
    не должен мешать работе. Возвращает путь файла или None."""
    try:
        if not (raw or "").strip():
            return None
        d = _corpus_dir()
        if not os.path.isdir(d):
            os.makedirs(d)
        existing = [f for f in os.listdir(d) if f.endswith(".txt")]
        if len(existing) >= _CORPUS_MAX_FILES:
            return None
        path = os.path.join(d, "fail_%d.txt" % int(time.time() * 1000))
        with open(path, "w", encoding="utf-8") as f:
            f.write(u"# parse error: %s\n" % (error or ""))
            f.write(raw)
        return path
    except Exception:
        return None


def _is_word_boundary(s, i, wlen):
    """v86.20: слово s[i:i+wlen] не является частью более длинного
    идентификатора (TrueX, _None и т.п. не трогаем)."""
    before = s[i - 1] if i > 0 else u''
    after = s[i + wlen] if i + wlen < len(s) else u''

    def wordish(ch):
        return bool(ch) and (ch.isalnum() or ch == u'_')

    return not wordish(before) and not wordish(after)


def _normalize_llm_literals(cand):
    """v86.20 (восстанавливающий JSON, часть 1): типовые «python-измы»
    нейросетей ВНЕ строковых значений: True/False/None -> true/false/null,
    комментарии // ... и /* ... */ убираются. Содержимое строк не трогается
    (посимвольный проход с учётом экранирования)."""
    if not cand:
        return cand
    out = []
    i = 0
    n = len(cand)
    in_str = False
    while i < n:
        c = cand[i]
        if in_str:
            out.append(c)
            if c == u'\\' and i + 1 < n:
                out.append(cand[i + 1])
                i += 2
                continue
            if c == u'"':
                in_str = False
            i += 1
            continue
        if c == u'"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == u'/' and i + 1 < n and cand[i + 1] == u'/':
            j = cand.find(u'\n', i)
            i = n if j == -1 else j
            continue
        if c == u'/' and i + 1 < n and cand[i + 1] == u'*':
            j = cand.find(u'*/', i + 2)
            i = n if j == -1 else j + 2
            continue
        replaced = False
        for word, repl in ((u'True', u'true'), (u'False', u'false'), (u'None', u'null')):
            if cand.startswith(word, i) and _is_word_boundary(cand, i, len(word)):
                out.append(repl)
                i += len(word)
                replaced = True
                break
        if not replaced:
            out.append(c)
            i += 1
    return u''.join(out)


def _convert_single_quoted_json(cand):
    """v86.20 (восстанавливающий JSON, часть 2): JSON с одинарными
    кавычками ({'action': 'plan'}) -> двойные. Применяется только если
    одинарных кавычек заметно больше, чем двойных — иначе легко
    испортить апострофы внутри нормальных строк. Внутренние двойные
    кавычки экранируются, \\' -> '. Если эвристика не подходит —
    текст возвращается как есть (дедупликация кандидатов его отбросит)."""
    if not cand or cand.count(u"'") < 2:
        return cand
    if cand.count(u'"') * 2 > cand.count(u"'"):
        return cand
    out = []
    i = 0
    n = len(cand)
    in_str = False
    while i < n:
        c = cand[i]
        if not in_str:
            if c == u"'":
                in_str = True
                out.append(u'"')
            else:
                out.append(c)
            i += 1
            continue
        if c == u'\\' and i + 1 < n:
            if cand[i + 1] == u"'":
                out.append(u"'")
            else:
                out.append(c)
                out.append(cand[i + 1])
            i += 2
            continue
        if c == u"'":
            in_str = False
            out.append(u'"')
            i += 1
            continue
        if c == u'"':
            out.append(u'\\"')
            i += 1
            continue
        out.append(c)
        i += 1
    return u''.join(out)


def _build_candidates(raw):
    """v86.7: упорядоченный список (метка, текст) кандидатов разбора БЕЗ
    дублей — раньше комбинации починок давали одинаковые строки, и
    json.loads гонялся по мегабайтным дублям впустую. Метка попадает в лог
    метрик, чтобы было видно, какая починка спасла разбор."""
    base = _strip_code_fences(raw)
    pairs = [(u"как есть", base),
             (u"первый объект {…}", _extract_first_json_object(base)),
             (u"жадный вырез {…}", _extract_json_object(base))]
    for label, cand in list(pairs):
        esc = _escape_raw_newlines_in_strings(cand)
        rep = _repair_unescaped_inner_quotes(cand)
        rep_esc = _repair_unescaped_inner_quotes(esc)
        # v86.20: восстанавливающий JSON — python-литералы/комментарии и
        # одинарные кавычки (типовые ошибки нейросетей). Дедупликация ниже
        # отбрасывает варианты-пустышки, так что лишних json.loads не будет.
        lit = _normalize_llm_literals(cand)
        lit_esc = _normalize_llm_literals(esc)
        sq = _convert_single_quoted_json(cand)
        sq_lit = _normalize_llm_literals(sq)
        pairs.extend([
            (label + u" + запятые", _remove_trailing_commas(cand)),
            (label + u" + переносы", esc),
            (label + u" + переносы + запятые", _remove_trailing_commas(esc)),
            (label + u" + кавычки", rep),
            (label + u" + кавычки + запятые", _remove_trailing_commas(rep)),
            (label + u" + переносы + кавычки", rep_esc),
            (label + u" + переносы + кавычки + запятые", _remove_trailing_commas(rep_esc)),
            (label + u" + литералы/комментарии", lit),
            (label + u" + литералы/комментарии + запятые", _remove_trailing_commas(lit)),
            (label + u" + переносы + литералы", lit_esc),
            (label + u" + переносы + литералы + запятые", _remove_trailing_commas(lit_esc)),
            (label + u" + одинарные кавычки", sq),
            (label + u" + одинарные кавычки + литералы", sq_lit),
            (label + u" + одинарные кавычки + литералы + запятые", _remove_trailing_commas(sq_lit)),
        ])
    for k, cand in enumerate(_find_action_json_candidates(base)):
        pairs.append((u"вложенный объект №%d" % (k + 1), cand))
    seen = set()
    out = []
    for label, cand in pairs:
        if cand and cand not in seen:
            seen.add(cand)
            out.append((label, cand))
    return out


_REF_BLOCK_RE_CACHE = {}
_REF_BLOCK_LENIENT_RE_CACHE = {}


def _extract_ref_block(raw, label, info=None, _fuzzy=True):
    """v86.9: ищет тело content_ref/search_ref/replace_ref — сырой блок
    ===МЕТКА===\n...\n===END_МЕТКА=== в тексте actionRaw (raw), ПОСЛЕ JSON,
    но внутри того же ```agent_action. Регэксп привязан к конкретной метке
    из самого JSON, а не угадывает границы вслепую — случайное "===" в
    комментарии кода не совпадёт с чужой меткой (не тот label/END_label).

    v86.18 (терпимый разбор «невалидных» ответов): если строгий блок не
    найден (модель забыла или оборвала ===END_МЕТКА===), пробуем терпимый
    вариант: тело от ===МЕТКА=== до СЛЕДУЮЩЕГО маркера вида ===ЧТО-ТО===
    (другая метка, чужой END, ===DONE===) или до конца текста. Лучше принять
    содержимое без идеальной обёртки (с громким предупреждением в консоли
    и последующей проверкой линтерами), чем отбросить весь шаг плана."""
    if not raw or not label or not isinstance(label, str):
        return None
    pat = _REF_BLOCK_RE_CACHE.get(label)
    if pat is None:
        pat = re.compile(
            r"===\s*" + re.escape(label) + r"\s*===\r?\n(.*?)\r?\n===\s*END_" + re.escape(label) + r"\s*===",
            re.DOTALL,
        )
        _REF_BLOCK_RE_CACHE[label] = pat
    m = pat.search(raw)
    if m:
        return m.group(1)
    lpat = _REF_BLOCK_LENIENT_RE_CACHE.get(label)
    if lpat is None:
        lpat = re.compile(
            r"===\s*" + re.escape(label) + r"\s*===\r?\n(.*?)"
            r"(?=\r?\n===[^\r\n]{0,120}===[ \t]*(?:\r?\n|$)|\Z)",
            re.DOTALL,
        )
        _REF_BLOCK_LENIENT_RE_CACHE[label] = lpat
    m = lpat.search(raw)
    if not m:
        if _fuzzy:
            # v86.24: пробуем нечёткую метку (FILE1 ≈ FILE_1, без регистра).
            return _extract_ref_block_fuzzy(raw, label, info)
        return None
    body = m.group(1)
    if not body.strip():
        return None
    if isinstance(info, dict):
        info["lenient"] = True
    print(u"[parser_base] ВНИМАНИЕ: у метки %s не найден закрывающий ===END_%s=== — "
          u"тело принято до следующего маркера/конца текста (терпимый разбор, "
          u"v86.18). Содержимое могло быть оборвано — проверь итоговый файл."
          % (label, label))
    return body


_NORM_LABEL_RE = re.compile(r"[^a-z0-9]+")


def _norm_label(s):
    """v86.24: нормализованная форма метки: без регистра, '_' и '-'."""
    return _NORM_LABEL_RE.sub(u"", (s or u"").lower())


_ANY_LABEL_RE = re.compile(r"(?m)^===\s*([A-Za-z0-9_\-]+)\s*===")


def _extract_ref_block_fuzzy(raw, label, info=None):
    """v86.24: нечёткий поиск метки — модель могла написать ===FILE1===
    вместо ===FILE_1=== или сменить регистр. Совпадение считается по
    нормализованной форме (_norm_label); принимается только ЕДИНСТВЕННЫЙ
    кандидат — при неоднозначности безопаснее считать тело не найденным
    (дальше сработает автодосыл v86.22)."""
    want = _norm_label(label)
    if not raw or not want:
        return None
    cands = []
    for lab in _ANY_LABEL_RE.findall(raw):
        u = lab.upper()
        if u.startswith(u"END_") or u == u"DONE":
            continue
        if lab != label and _norm_label(lab) == want and lab not in cands:
            cands.append(lab)
    if len(cands) != 1:
        if len(cands) > 1:
            print(u"[parser_base] метка %s: несколько нечётких кандидатов (%s) — "
                  u"не рискую, считаю тело не найденным (v86.24)."
                  % (label, u", ".join(cands)))
        return None
    actual = cands[0]
    body = _extract_ref_block(raw, actual, info, _fuzzy=False)
    if body is not None:
        if isinstance(info, dict):
            info["fuzzy_label"] = actual
        print(u"[parser_base] метка %s не найдена, но есть нечёткий вариант "
              u"===%s=== — тело взято по нему (v86.24)." % (label, actual))
    return body


_FENCE_BODY_RE = re.compile(r"(?ms)^```[^\r\n]*\r?\n(.*?)\r?\n```[ \t]*$")


def _resolve_refs_from_fences(obj, raw, missing):
    """v86.24: запасной путь — модель проигнорировала протокол
    ===МЕТКА=== и прислала тела файлов обычными ```-блоками. Строгое
    правило: применяется только когда ЧИСЛО закрытых ```-блоков (без
    ```json-обёртки самого JSON действия) В ТОЧНОСТИ равно числу
    неразрешённых ссылок — тогда тела подставляются ПО ПОРЯДКУ
    СЛЕДОВАНИЯ. Поля помечаются lenient_transfer_fields (v86.22): если
    линтер недоволен, модель попросят прислать файл ЦЕЛИКОМ заново.
    Возвращает новый список missing (пустой при успехе)."""
    if not missing or not raw or not isinstance(obj, dict):
        return missing
    steps = obj.get("steps")
    units = [obj] + (steps if isinstance(steps, list) else [])
    pending = []
    for unit in units:
        if not isinstance(unit, dict):
            continue
        for ref_key, target_key in _REF_FIELD_MAP:
            if unit.get(ref_key):
                pending.append((unit, ref_key, target_key))
    if not pending or len(pending) != len(missing):
        return missing
    bodies = []
    for b in _FENCE_BODY_RE.findall(raw):
        t = b.lstrip()
        if t.startswith(u"{") and u'"action"' in b:
            continue  # это сам JSON действия в ```-обёртке, не тело файла
        bodies.append(b)
    if len(bodies) != len(pending):
        if bodies:
            print(u"[parser_base] метки %s не найдены, а число ```-блоков (%d) "
                  u"не совпадает с числом ссылок (%d) — по порядку не рискую "
                  u"(v86.24)." % (u", ".join(missing), len(bodies), len(pending)))
        return missing
    for (unit, ref_key, target_key), body in zip(pending, bodies):
        label = unit.get(ref_key)
        unit[target_key] = body
        unit.pop(ref_key, None)
        lf = unit.setdefault("lenient_transfer_fields", [])
        if target_key not in lf:
            lf.append(target_key)
        print(u"[parser_base] метка %s не найдена — тело взято из ```-блока по "
              u"порядку следования и помечено как возможно неполное (v86.24)."
              % label)
    return []


_REF_FIELD_MAP = (("content_ref", "content"), ("search_ref", "search"), ("replace_ref", "replace"))


def _resolve_one_ref(step, raw, missing):
    """Подставляет *_ref в обычные текстовые поля ОДНОГО действия/шага плана."""
    if not isinstance(step, dict):
        return
    for ref_key, target_key in _REF_FIELD_MAP:
        label = step.get(ref_key)
        if not label:
            continue
        _ref_info = {}
        body = _extract_ref_block(raw, label, _ref_info)
        if body is None:
            missing.append(label)
            continue
        step[target_key] = body
        step.pop(ref_key, None)
        # v86.25: контрольная сумма строк — если модель объявила
        # "<ref>_lines" (например content_ref_lines), сверяем с фактом.
        declared = step.pop(ref_key + "_lines", None)
        if declared is not None:
            try:
                declared = int(declared)
            except (TypeError, ValueError):
                declared = None
        if declared is not None:
            actual = len(body.split("\n"))
            if declared != actual:
                print(u"[parser_base] ВНИМАНИЕ: у метки %s объявлено %d строк(и), "
                      u"а получено %d — тело могло быть обрезано при передаче "
                      u"(v86.25)." % (label, declared, actual))
                _ref_info["lines_mismatch"] = True
        # v86.22: помечаем терпимо восстановленные/подозрительные поля —
        # при провале линтера main.py попросит прислать файл ЦЕЛИКОМ заново.
        if _ref_info.get("lenient") or _ref_info.get("lines_mismatch"):
            _lf = step.setdefault("lenient_transfer_fields", [])
            if target_key not in _lf:
                _lf.append(target_key)


def _resolve_content_refs(obj, raw):
    """v86.9: превращает content_ref/search_ref/replace_ref в обычные
    content/search/replace ДО того, как action уйдёт в main.py — вся
    остальная система (валидация плана, patch на диск, tscn-линт,
    self-heal, mini-lich) работает НЕИЗМЕНЁННОЙ, видя только привычные
    поля. Возвращает (obj, missing_labels): missing_labels — метки, для
    которых тело не найдено (сигнал на self-heal просить модель переслать)."""
    if not isinstance(obj, dict):
        return obj, []
    missing = []
    _resolve_one_ref(obj, raw, missing)
    if (obj.get("action") == "project_command"
            and isinstance(obj.get("command"), dict)
            and obj["command"].get("type") == "atomic_files"):
        nested = obj["command"].get("operations")
    else:
        nested = obj.get("operations") if obj.get("action") == "transaction" else obj.get("steps")
    if isinstance(nested, list):
        for step in nested:
            _resolve_one_ref(step, raw, missing)
    if missing:
        # v86.24: запасной путь — тела из ```-блоков по порядку следования.
        fallback = obj
        if (obj.get("action") == "project_command"
                and isinstance(obj.get("command"), dict)
                and obj["command"].get("type") == "atomic_files"):
            fallback = {"steps": nested}
        missing = _resolve_refs_from_fences(fallback, raw, missing)
    return obj, missing


_KNOWN_ACTIONS = {u"plan", u"create_file", u"patch_file", u"move_file", u"rename_file",
                  u"rename_node", u"reparent_node", u"delete_node",
                  u"read_file", u"read_files", u"read_function", u"copy_file",
                  u"ask_librarian", u"gather_context", u"rename_symbol", u"edit_scene", u"create_scene",
                  u"edit_project_settings", u"edit_resource", u"transaction", u"project_command",
                  u"inspect_runtime", u"run_check", u"parse_error"}

_ACTION_SYNONYMS = {
    u"create": u"create_file", u"write_file": u"create_file",
    u"new_file": u"create_file", u"add_file": u"create_file",
    u"createfile": u"create_file", u"write": u"create_file",
    u"patch": u"patch_file", u"edit_file": u"patch_file",
    u"modify_file": u"patch_file", u"update_file": u"patch_file",
    u"patchfile": u"patch_file", u"edit": u"patch_file",
    u"move": u"move_file", u"rename": u"move_file",
    u"rename_file": u"rename_file", u"refactor_file": u"rename_file",
    u"safe_rename": u"rename_file", u"renamefile": u"rename_file", u"movefile": u"move_file",
    u"rename_node": u"rename_node", u"refactor_node": u"rename_node", u"renamenode": u"rename_node",
    u"reparent_node": u"reparent_node", u"reparentnode": u"reparent_node", u"move_node": u"reparent_node", u"movenode": u"reparent_node",
    u"delete_node": u"delete_node", u"deletenode": u"delete_node", u"remove_node": u"delete_node", u"removenode": u"delete_node",
    u"renamesymbol": u"rename_symbol", u"refactor_symbol": u"rename_symbol",
    u"editscene": u"edit_scene", u"scene_edit": u"edit_scene",
    u"createscene": u"create_scene", u"scene_create": u"create_scene",
    u"editprojectsettings": u"edit_project_settings", u"project_settings": u"edit_project_settings",
    u"editresource": u"edit_resource", u"resource_edit": u"edit_resource",
    u"batch_transaction": u"transaction", u"atomic_transaction": u"transaction",
    u"projectcommand": u"project_command", u"agent_command": u"project_command",
    u"read": u"read_file", u"readfile": u"read_file",
    u"open_file": u"read_file",
    u"copy": u"copy_file", u"copyfile": u"copy_file",
    # v105.15: ask_librarian — обязательное ПЕРВОЕ действие разведки
    # (agent_prompts, критическое правило 5), поэтому путь горячий.
    # Раньше действия не было ни в _KNOWN_ACTIONS, ни здесь: "Ask_Librarian"
    # и "ask-librarian" не приводились к норме, не совпадали со строгим
    # сравнением в main.py и уезжали в pending_action — пользователю
    # показывалось подтверждение действия, которое затем отвергалось.
    u"librarian": u"ask_librarian", u"asklibrarian": u"ask_librarian",
    u"ask_library": u"ask_librarian", u"query_librarian": u"ask_librarian",
}

_DEST_SYNONYMS = (u"destination", u"new_path", u"dest_path", u"target", u"to")
_READ_ACTIONS = (u"read_file", u"read_files", u"read_function")
_TEXT_LIST_FIELDS = (u"content", u"search", u"replace")
_ACTION_WRAPPERS = (u"arguments", u"input", u"tool_input")


def _unwrap_action_wrapper(obj, fixes):
    """Разворачивает только одну однозначную tool-call обёртку."""
    if not isinstance(obj, dict) or obj.get(u"action"):
        return obj
    wrappers = [key for key in _ACTION_WRAPPERS if isinstance(obj.get(key), dict)]
    if len(wrappers) != 1:
        return obj
    wrapper = wrappers[0]
    if set(obj) - {wrapper, u"tool_name", u"name"}:
        return obj
    nested = dict(obj[wrapper])
    tool_name = obj.get(u"tool_name") or obj.get(u"name")
    if tool_name is not None and not isinstance(tool_name, str):
        return obj
    if not nested.get(u"action"):
        if not tool_name:
            return obj
        nested[u"action"] = tool_name
    elif tool_name:
        inner = str(nested[u"action"]).strip().lower().replace(u"-", u"_").replace(u" ", u"_")
        outer = str(tool_name).strip().lower().replace(u"-", u"_").replace(u" ", u"_")
        if _ACTION_SYNONYMS.get(inner, inner) != _ACTION_SYNONYMS.get(outer, outer):
            return obj
    fixes.append(u"обёртка %s -> action" % wrapper)
    return nested


def _coerce_one_action(d, fixes, prefix):
    """v86.21: мягкое приведение ОДНОГО действия к схеме (in-place).
    Только безопасные однозначные починки. Поглощённый alias удаляется;
    конфликтующие значения остаются для явного отказа строгого валидатора."""
    act = d.get(u"action")
    if isinstance(act, str):
        norm = act.strip().lower().replace(u"-", u"_").replace(u" ", u"_")
        if norm not in _KNOWN_ACTIONS and norm in _ACTION_SYNONYMS:
            new = _ACTION_SYNONYMS[norm]
            fixes.append(prefix + u"action '%s' -> '%s'" % (act, new))
            d[u"action"] = new
        elif norm in _KNOWN_ACTIONS and norm != act:
            fixes.append(prefix + u"action '%s' -> '%s'" % (act, norm))
            d[u"action"] = norm
    act = d.get(u"action")
    if act in _READ_ACTIONS:
        if not d.get(u"paths") and isinstance(d.get(u"path"), str):
            d[u"paths"] = [d[u"path"]]
            fixes.append(prefix + u"path -> paths (список из 1)")
        if isinstance(d.get(u"paths"), str):
            d[u"paths"] = [d[u"paths"]]
            fixes.append(prefix + u"paths: строка -> список")
    else:
        p = d.get(u"path")
        if (isinstance(p, list) and len(p) == 1
                and isinstance(p[0], str)):
            d[u"path"] = p[0]
            fixes.append(prefix + u"path: список из 1 -> строка")
        ps = d.get(u"paths")
        if (not d.get(u"path") and isinstance(ps, list) and len(ps) == 1
                and isinstance(ps[0], str)):
            d[u"path"] = ps[0]
            d.pop(u"paths", None)
            fixes.append(prefix + u"paths (список из 1) -> path")
        elif (isinstance(d.get(u"path"), str) and isinstance(ps, list)
              and ps == [d[u"path"]]):
            d.pop(u"paths", None)
            fixes.append(prefix + u"лишний paths совпадает с path")
    if act in (u"move_file", u"rename_file"):
        aliases = [(syn, d.get(syn)) for syn in _DEST_SYNONYMS
                   if isinstance(d.get(syn), str) and d.get(syn)]
        values = {value for _syn, value in aliases}
        if not d.get(u"dest") and aliases and len(values) == 1:
            d[u"dest"] = aliases[0][1]
            for syn, _value in aliases:
                d.pop(syn, None)
            fixes.append(prefix + u"%s -> dest" % u"/".join(syn for syn, _value in aliases))
        elif (isinstance(d.get(u"dest"), str) and aliases
              and values == {d[u"dest"]}):
            for syn, _value in aliases:
                d.pop(syn, None)
            fixes.append(prefix + u"лишний alias назначения совпадает с dest")
    if act == u"rename_node":
        if not d.get(u"node_path") and d.get(u"node"):
            d[u"node_path"] = d.pop(u"node")
            fixes.append(prefix + u"node -> node_path")
        if not d.get(u"new_name") and d.get(u"name"):
            d[u"new_name"] = d.pop(u"name")
            fixes.append(prefix + u"name -> new_name")
    if act == u"reparent_node":
        if not d.get(u"node_path") and d.get(u"node"):
            d[u"node_path"] = d.pop(u"node")
            fixes.append(prefix + u"node -> node_path")
        if not d.get(u"new_parent") and d.get(u"parent"):
            d[u"new_parent"] = d.pop(u"parent")
            fixes.append(prefix + u"parent -> new_parent")
    if act == u"delete_node":
        if not d.get(u"node_path") and d.get(u"node"):
            d[u"node_path"] = d.pop(u"node")
            fixes.append(prefix + u"node -> node_path")
        if not d.get(u"cleanup_code") and d.get(u"cleanup"):
            d[u"cleanup_code"] = d.pop(u"cleanup")
            fixes.append(prefix + u"cleanup -> cleanup_code")
    for field in _TEXT_LIST_FIELDS:
        v = d.get(field)
        if (isinstance(v, list) and v
                and all(isinstance(x, str) for x in v)):
            d[field] = u"\n".join(v)
            fixes.append(prefix + u"%s: список строк -> текст" % field)


def coerce_action_schema(obj):
    """v86.21 (приведение к схеме, третий пункт плана улучшений):
    после успешного разбора JSON мягко чинит типовые отклонения от
    схемы: синонимы действий (create/patch/move/rename/read/copy и
    регистр/дефисы/пробелы), path<->paths, синонимы dest у move_file,
    content/search/replace списком строк -> текст. Шаги плана
    обрабатываются рекурсивно. Возвращает (obj, список починок) —
    пустой список означает, что объект уже соответствовал схеме.
    Неизвестные действия не трогаются — их обработает штатная
    валидация main.py с понятной ошибкой для самоисцеления."""
    fixes = []
    if not isinstance(obj, dict):
        return obj, fixes
    obj = _unwrap_action_wrapper(obj, fixes)
    _coerce_one_action(obj, fixes, u"")
    steps = obj.get(u"steps")
    if obj.get(u"action") == u"plan" and isinstance(steps, list):
        for k, step in enumerate(steps):
            if isinstance(step, dict):
                _coerce_one_action(step, fixes, u"шаг %d: " % (k + 1))
    operations = obj.get(u"operations")
    if obj.get(u"action") == u"transaction" and isinstance(operations, list):
        for k, operation in enumerate(operations):
            if isinstance(operation, dict):
                _coerce_one_action(operation, fixes, u"операция %d: " % (k + 1))
    command = obj.get(u"command")
    if (obj.get(u"action") == u"project_command" and isinstance(command, dict)
            and command.get(u"type") == u"atomic_files"):
        for k, operation in enumerate(command.get(u"operations") or []):
            if isinstance(operation, dict):
                _coerce_one_action(operation, fixes, u"операция %d: " % (k + 1))
    return obj, fixes


def parse_action_json(raw: str):
    """Пытается распарсить JSON блока agent_action.
    Возвращает (dict_or_None, error_message_or_None).

    v86.7: кандидаты без дублей и с метками (_build_candidates); среди
    успешно разобранных предпочитается объект С КЛЮЧОМ "action" — раньше
    побеждал ПЕРВЫЙ разобравшийся кандидат, даже если это был посторонний
    JSON-фрагмент из текста ответа. Провалы копятся в золотой корпус
    (_save_corpus_sample), счётчики — в _PARSE_STATS."""
    if raw is None:
        return None, None
    # v86.2: невидимые символы из DOM (NBSP/NUL/zero-width) ломают json.loads
    raw = sanitize_llm_text(raw)
    candidates = _build_candidates(raw)
    last_error = None
    winner = None
    win_idx = -1
    fallback = None
    fallback_idx = -1
    for idx, (_label, cand) in enumerate(candidates):
        try:
            obj = json.loads(cand)
        except Exception as e:
            last_error = str(e)
            continue
        if isinstance(obj, dict) and obj.get("action"):
            winner, win_idx = obj, idx
            break
        if fallback is None:
            fallback, fallback_idx = obj, idx
    if winner is None and fallback is not None:
        winner, win_idx = fallback, fallback_idx
    if winner is not None:
        if win_idx == 0:
            _PARSE_STATS["ok_first"] += 1
        else:
            _PARSE_STATS["ok_repaired"] += 1
            print(u"[parser_base] JSON разобран починкой «%s» (итого: сразу=%d, починкой=%d, json_repair=%d, провал=%d)"
                  % (candidates[win_idx][0], _PARSE_STATS["ok_first"], _PARSE_STATS["ok_repaired"],
                     _PARSE_STATS["ok_json_repair"], _PARSE_STATS["fail"]))
        winner, _missing_refs = _resolve_content_refs(winner, raw)
        if _missing_refs:
            _PARSE_STATS["ref_missing"] += 1
            _ref_err = (u"не найдено тело для метки(ок) %s — ожидался блок ===МЕТКА===...===END_МЕТКА=== "
                        u"внутри того же блока agent_action, после JSON"
                        % u", ".join(sorted(set(_missing_refs))))
            saved = _save_corpus_sample(raw, _ref_err)
            if saved:
                print(u"[parser_base] для content_ref/search_ref/replace_ref не найдено тело — образец сохранён в золотой корпус: %s" % saved)
            return None, _ref_err
        winner, _schema_fixes = coerce_action_schema(winner)
        # Ref fields can be nested under project_command.command.operations.
        # Re-resolve after schema coercion so aliases do not hide that shape.
        winner, _missing_refs = _resolve_content_refs(winner, raw)
        if _missing_refs:
            return None, (u"не найдено тело для метки(ок) %s"
                          % u", ".join(sorted(set(_missing_refs))))
        if _schema_fixes:
            print(u"[parser_base] действие приведено к схеме: %s (v86.21)" % u"; ".join(_schema_fixes))
        return winner, None
    try:
        from json_repair import repair_json
        fixed = repair_json(_extract_json_object(_strip_code_fences(raw)))
        obj = json.loads(fixed)
        _PARSE_STATS["ok_json_repair"] += 1
        print(u"[parser_base] JSON разобран только внешним json_repair (итого: сразу=%d, починкой=%d, json_repair=%d, провал=%d)"
              % (_PARSE_STATS["ok_first"], _PARSE_STATS["ok_repaired"],
                 _PARSE_STATS["ok_json_repair"], _PARSE_STATS["fail"]))
        obj, _missing_refs2 = _resolve_content_refs(obj, raw)
        if _missing_refs2:
            _PARSE_STATS["ref_missing"] += 1
            _ref_err2 = (u"не найдено тело для метки(ок) %s — ожидался блок ===МЕТКА===...===END_МЕТКА=== "
                         u"внутри того же блока agent_action, после JSON"
                         % u", ".join(sorted(set(_missing_refs2))))
            return None, _ref_err2
        obj, _schema_fixes2 = coerce_action_schema(obj)
        if _schema_fixes2:
            print(u"[parser_base] действие приведено к схеме: %s (v86.21)" % u"; ".join(_schema_fixes2))
        return obj, None
    except Exception as e:
        last_error = "%s; json_repair: %s" % (last_error, e)
    _PARSE_STATS["fail"] += 1
    saved = _save_corpus_sample(raw, last_error)
    if saved:
        print(u"[parser_base] ответ не разобран — образец сохранён в золотой корпус: %s" % saved)
    return None, last_error


def _looks_json_balanced(raw: str) -> bool:
    """Грубая проверка баланса скобок/кавычек."""
    if not raw:
        return False
    depth = 0
    in_string = False
    escape = False
    for ch in raw:
        if in_string:
            if escape:
                escape = False
            elif ch == '\\':
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in '{[':
            depth += 1
        elif ch in '}]':
            depth -= 1
    return (not in_string) and depth == 0


def _find_action_json_candidates(raw: str):
    """Страховка на случай, если сайт отрисует блок agent_action ВНЕ
    ожидаемых тегов (не в <pre>/<code>, а обычным текстом ответа) —
    ищет ВСЕ подстроки, похожие на JSON-объект agent_action, начиная от
    каждой '{', после которой вскоре встречается '"action"', и вырезает
    сбалансированный (с учётом JSON-строк) объект до парной '}'."""
    out = []
    if not raw:
        return out
    n = len(raw)
    i = 0
    while i < n:
        if raw[i] != '{':
            i += 1
            continue
        if '"action"' not in raw[i:i + 40]:
            i += 1
            continue
        depth = 0
        in_string = False
        escape = False
        j = i
        end = -1
        while j < n:
            ch = raw[j]
            if in_string:
                if escape:
                    escape = False
                elif ch == '\\':
                    escape = True
                elif ch == '"':
                    in_string = False
            else:
                if ch == '"':
                    in_string = True
                elif ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        end = j
                        break
            j += 1
        if end != -1:
            out.append(raw[i:end + 1])
            i = end + 1
        else:
            i += 1
    return out


# ---------------------------------------------------------------------------
# Терпимый (lenient) разбор action=plan: битый ОДИН шаг не должен ронять
# весь план (v44). См. подробный комментарий над _reply_with_self_heal
# в main.py про мотивацию и общую схему восстановления.
# ---------------------------------------------------------------------------

def _extract_step_candidates(raw: str):
    """Вырезает СЫРЫЕ подстроки отдельных шагов из "steps": [...] с учётом
    баланса скобок и JSON-строк — работает, даже если JSON плана целиком не
    парсится (например, ОДИН шаг содержит несогласованное экранирование
    кавычек). Возвращает список сырых текстов "{...}" (по одному на шаг, в
    порядке появления в тексте) или [] если "steps": [ вообще не найдено.
    """
    out = []
    if not raw:
        return out
    m = re.search(r'"steps"\s*:\s*\[', raw)
    if not m:
        return out
    n = len(raw)
    i = m.end()          # сразу после '[' списка шагов
    bracket_depth = 1    # мы уже внутри этой '['
    in_string = False
    escape = False
    obj_start = None
    obj_depth = 0
    while i < n and bracket_depth > 0:
        ch = raw[i]
        if in_string:
            if escape:
                escape = False
            elif ch == '\\':
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
        elif ch == '{':
            if obj_start is None:
                obj_start = i
            obj_depth += 1
        elif ch == '}':
            obj_depth -= 1
            if obj_depth == 0 and obj_start is not None:
                out.append(raw[obj_start:i + 1])
                obj_start = None
        elif ch == '[':
            bracket_depth += 1
        elif ch == ']':
            bracket_depth -= 1
        i += 1
    return out


def parse_plan_lenient(raw: str):
    """Терпимый разбор ответа модели, похожего на action=plan, когда обычный
    parse_action_json не смог разобрать его ЦЕЛИКОМ (обычно из-за
    несогласованного экранирования кавычек внутри содержимого ОДНОГО шага —
    например, .tscn-контента). Разбирает КАЖДЫЙ шаг из "steps": [...] ПО
    ОТДЕЛЬНОСТИ, чтобы один битый шаг не ронял остальные, уже корректные.

    Возвращает {"description": str, "good_steps": [{"index", "step"}, ...],
    "bad_steps": [{"index", "raw", "error"}, ...]} — или None, если raw
    вообще не похож на план (нет ни "action":"plan", ни "steps": [ в тексте).
    """
    if not raw:
        return None
    base = _strip_code_fences(raw)
    if '"plan"' not in base or '"action"' not in base:
        return None
    step_candidates = _extract_step_candidates(base)
    if not step_candidates:
        return None
    description = ""
    dm = re.search(r'"description"\s*:\s*"((?:[^"\\]|\\.)*)"', base)
    if dm:
        try:
            description = json.loads('"' + dm.group(1) + '"')
        except Exception:
            description = dm.group(1)
    good_steps, bad_steps = [], []
    for idx, cand in enumerate(step_candidates):
        step_obj, err = parse_action_json(cand)
        if isinstance(step_obj, dict) and step_obj.get("action"):
            good_steps.append({"index": idx, "step": step_obj})
        else:
            bad_steps.append({"index": idx, "raw": cand, "error": err or "не удалось разобрать JSON шага"})
    return {"description": description, "good_steps": good_steps, "bad_steps": bad_steps}


# ---------------------------------------------------------------------------
# Базовый класс парсера сайта
# ---------------------------------------------------------------------------

class BaseSiteParser:
    """Общий конвейер «отправить промпт -> дождаться -> прочитать ответ».

    Наследник обязан переопределить: count_answers, answer_len,
    extract_answer, find_input, insert_input, submit.
    Остальное — по желанию (значения по умолчанию безопасны).
    """

    LOG_TAG = "parser"            # префикс для печати в лог
    WINDOW_URL_MATCH = ""         # подстрока адреса вкладки сайта
    # v104.5: можно ли на этом сайте использовать план А (эмуляцию Ctrl+V через CDP).
    # False — сразу программный insert_input сайта (бывший план Б).
    # Репорт 24.07: AI Studio после эмулированного Ctrl+V стабильно отвечал
    # «permission denied» / «An internal error has occurred» на первую генерацию,
    # а со старой программной вставкой такого не было.
    PASTE_PLAN_A = True
    # v105: нужна ли этому сайту подмена document.visibilityState/hidden.
    # Раньше она ставилась при КАЖДОЙ отправке любому сайту — а это самый
    # заметный след автоматизации из всего, что делает агент: страница видит
    # подмену одной строкой JS. Нужна только там, где сайт придерживает рендер
    # в свёрнутом окне И ответ читается из DOM. Наследник может выставить False
    # (kimi: ответ целиком из сети), либо оставить None — тогда решает флаг
    # needs_visibility_spoof в sites.SITES по адресу вкладки.
    NEEDS_VISIBILITY_SPOOF = None
    # v105: можно ли страховать живой ввод программной вставкой, если сайт
    # игнорирует клавишную печать (см. mirror_input). Вставка через JS даёт
    # события с isTrusted == false — на сайте с жёсткой антибот-защитой это
    # лишний сигнал, причём НЕ разовый: зеркало вызывается каждые ~0.35 с, и
    # фолбэк пробуется заново при каждом провале печати. Такому сайту ставим
    # False: живой ввод молча выключится, отправка промпта не затронута.
    ALLOW_MIRROR_JS_FALLBACK = True
    # v105: подпись, дописываемая В ТЕЛО сообщения, когда сайт превратил вставку
    # во вложение (kimi: вставка >4000 байт становится .txt). Без неё сообщение
    # уходит вообще без текста — один файл, и модель не знает, что от неё хотят:
    # к файлу она относится как к справочному материалу, а не как к инструкции,
    # и протокол agent_action может не соблюсти. Подпись короткая (сильно меньше
    # порога вложения), поэтому сама во вложение не превращается.
    # Пустая строка — не дописывать ничего.
    ATTACHMENT_NOTE = (
        u"Выше приложен файл — это моё сообщение целиком (сайт превратил его в файл "
        u"из-за размера). Прочитай файл ПОЛНОСТЬЮ и выполни то, что в нём написано, "
        u"дословно соблюдая описанный там формат ответа."
    )
    START_PHASE = "жду начала ответа"

    TIMEOUT = 900                 # общий лимит ожидания ответа, с
    QUIET_PERIOD = 2.5            # тишина (длина не растёт, генерации нет), с
    HARD_QUIET_PERIOD = 45.0      # тишина по длине даже при «генерации», с
    POLL_INTERVAL = 0.25          # период опроса, с
    POST_QUIET_GRACE = 6.0        # добор после тишины (обрыв JSON и т.п.), с
    INPUT_RETRIES = 3
    # v88.7: сколько ждать появления поля ввода, если быстрые попытки не нашли
    # его (авто-инициализация шлёт промпт сразу после открытия сайта —
    # страница могла ещё грузиться, а старые 3x0.5 с роняли весь шаг).
    INPUT_WAIT_TIMEOUT = 45.0
    # сколько раз повторить submit, если confirm_sent вернул False (сообщение не ушло) —
    # прежде чем сдаваться и показывать ошибку пользователю.
    SEND_RETRIES = 2
    # v87.9: сколько раз автоматически нажать «Сгенерировать заново», если ответ
    # не дождались (таймаут) или он пришёл ПУСТЫМ (сервер сайта сбоил и оборвал
    # генерацию) — прежде чем отдать ошибку/пустоту пользователю. Работает только
    # у сайтов, где переопределён try_regenerate (пока qwen).
    REGENERATE_RETRIES = 2

    # ---- сайт-специфичные методы (переопределяются наследниками) ----

    def count_answers(self, driver):
        """Сколько ответов модели сейчас на странице."""
        raise NotImplementedError

    def answer_len(self, driver):
        """Длина текста ПОСЛЕДНЕГО ответа (без «размышлений»)."""
        raise NotImplementedError

    def answer_preview(self, driver):
        """Хвост ответа для живой трансляции (опционально)."""
        return ""

    def answer_stream(self, driver):
        """Полный текст ответа для живого стрима (опционально)."""
        return ""

    def is_generating(self, driver):
        """Идёт ли генерация прямо сейчас (опционально, подстраховка)."""
        return False

    def net_answer_ready(self, driver):
        """v88.12: сеть подтверждает, что ответ на НАШ запрос достримлен целиком.

        Переопределяется сайтами с сетевым монитором (qwen): True означает,
        что после submit() ушёл НОВЫЙ POST и его стрим уже завершён (FINISHED) —
        такому ответу сторожевой таймер верит сразу, без сравнения с базовым
        снимком и без второго подтверждающего замера.
        """
        return False

    def extract_answer(self, driver):
        """Полное извлечение: {'text': BBCode, 'actionRaw': str|None, 'error': ...}."""
        raise NotImplementedError

    def extract_raw_fallback(self, driver):
        """Грубое извлечение для «плана Б» (опционально):
        {'text': str, 'actionRaw': str|None} или None."""
        return None

    def get_live_activity(self, driver):
        """Чем модель занята сейчас: {'code': bool, 'lang': str} (опционально)."""
        return {"code": False, "lang": ""}

    def count_composer_attachments(self, driver):
        """v104.4: число карточек-вложений в ОБЛАСТИ ВВОДА (не в истории чата).
        Некоторые сайты (kimi) превращают большую вставку во вложение .txt —
        тогда текст поля и НЕ ДОЛЖЕН совпасть с промптом, а повторная вставка
        лишь плодит дубликаты файлов (репорт 24.07). None — сайт так не делает/неизвестно."""
        return None

    def find_input(self, driver):
        """Возвращает элемент поля ввода или None."""
        raise NotImplementedError

    def insert_input(self, driver, el, prompt):
        """Вставляет текст промпта в поле ввода."""
        raise NotImplementedError

    def before_submit(self, driver, el):
        """Действия между вставкой и отправкой (опционально)."""
        pass

    def submit(self, driver, el):
        """Отправляет сообщение."""
        raise NotImplementedError

    def after_submit(self, driver, el):
        """Действия сразу после отправки, например запасной клик (опционально)."""
        pass

    # ---- общая логика (менеджер парсинга) ----

    def confirm_sent(self, driver, el):
        """Убедиться, что сообщение реально ушло (наследник может проверить
        поле ввода). По умолчанию считаем, что отправлено."""
        return True

    def extract_answer_snapshot(self, driver):
        """v88.3: БЫСТРЫЙ одноразовый снимок последнего ответа ПЕРЕД отправкой.
        Нужен только для анти-дубля (сравнение подписи старого ответа с новым),
        поэтому полнота тел меток здесь не важна. Раньше вызывалась полная
        «устаканенная» выемка extract_answer(): если последний ответ в DOM
        обрезан (нет тел ===FILE_N===), она перечитывала его до 8×2.5 с —
        текст уже вставлен в поле, а отправка задерживалась на ~20 с
        (репорт тестера 23.07). Наследники с быстрым одноразовым чтением
        переопределяют этот метод; по умолчанию — старое поведение."""
        return self.extract_answer(driver)

    def _insert_text_matches(self, field_text, prompt):
        """v88.4: совпадает ли текст поля ввода с отправляемым промптом
        (идея тестера 23.07: сверять строки, чтобы случайно не отправить
        НЕ ТО сообщение). Сравнение БЕЗ пробельных символов:
        contenteditable-поля меняют переводы строк/пробелы (<br>, NBSP)
        при вставке, поэтому дословное сравнение давало бы ложные «не совпало»."""
        def _norm(s):
            value = (s or u"").replace(u"\r\n", u"\n").replace(u"\r", u"\n")
            value = value.replace(u"\u00a0", u" ")
            return value[:-1] if value.endswith(u"\n") else value
        return _norm(field_text) == _norm(prompt)

    def _field_text_too_short(self, field_text, prompt):
        """v104.8: явно ли текст поля КОРОЧЕ отправляемого (сравнение длин
        без пробельных символов). True — в поле обрезок недоехавшей вставки
        или вовсе чужой текст (например, зеркалированный ввод панели), и
        отправлять его «как есть» НЕЛЬЗЯ (репорт 24.07: qwen отправил голое
        задание, а доехавшая позже вставка ушла вторым сообщением)."""
        def _n(s):
            return len(u"".join((s or u"").split()))
        need = _n(prompt)
        return bool(need) and _n(field_text) < int(need * 0.9)

    def _read_field_text_quick(self, driver, el):
        """Быстрое чтение текста поля (textarea/input/contenteditable)."""
        try:
            val = driver.execute_script(
                "var e=arguments[0]; if(!e) return '';"
                " var t=(e.tagName||'').toUpperCase();"
                " if(t==='TEXTAREA'||t==='INPUT') return e.value||'';"
                " return e.innerText||e.textContent||'';", el)
        except Exception:
            return u""
        return val if isinstance(val, str) else (u"" if val is None else str(val))

    def _set_clipboard_text(self, driver, text):
        """Кладёт text в буфер обмена страницы (для последующего Ctrl+V).

        1) CDP Browser.grantPermissions + navigator.clipboard.writeText
        2) запасной execCommand('copy') через скрытый textarea
        Возвращает True, если хотя бы один способ не упал с исключением.
        """
        text = u"" if text is None else (text if isinstance(text, str) else str(text))
        # Разрешение clipboard (Chrome) — best effort
        try:
            origin = driver.execute_script("return location.origin;") or ""
            if origin and origin.startswith("http") and hasattr(driver, "execute_cdp_cmd"):
                try:
                    driver.execute_cdp_cmd("Browser.grantPermissions", {
                        "origin": origin,
                        "permissions": ["clipboardReadWrite", "clipboardSanitizedWrite"],
                    })
                except Exception:
                    pass
        except Exception:
            pass
        # async clipboard API
        try:
            ok = driver.execute_async_script(
                "var text=arguments[0], cb=arguments[arguments.length-1];"
                " try {"
                "   if (!navigator.clipboard || !navigator.clipboard.writeText) { cb(false); return; }"
                "   navigator.clipboard.writeText(text).then(function(){ cb(true); })"
                "     .catch(function(){ cb(false); });"
                " } catch (e) { cb(false); }",
                text)
            if ok:
                return True
        except Exception:
            pass
        # fallback: hidden textarea + execCommand('copy')
        try:
            ok = driver.execute_script(
                "var text=arguments[0];"
                " var ta=document.getElementById('__godot_agent_clip_ta');"
                " if(!ta){ ta=document.createElement('textarea');"
                "   ta.id='__godot_agent_clip_ta';"
                "   ta.setAttribute('readonly','');"
                "   ta.style.cssText='position:fixed;left:-9999px;top:0;opacity:0;';"
                "   document.body.appendChild(ta); }"
                " ta.value=text; ta.focus(); ta.select();"
                " try { return document.execCommand('copy'); } catch(e) { return false; }",
                text)
            return bool(ok)
        except Exception:
            return False

    def _verify_clipboard_text(self, driver, text):
        """v88.16: сверить содержимое буфера обмена с text (починка «плана А»).

        Репорт 23.07: после Ctrl+V в поле оказалось 50 симв. вместо 22198 —
        вероятнее всего вставилось СТАРОЕ содержимое буфера (запись не удалась,
        хотя execCommand('copy') вернул true). Теперь буфер сверяем явно.

        Возвращает True/False, либо None, если буфер прочитать нельзя
        (нет permission/фокуса документа) — тогда решаем по итогу самого paste.
        """
        try:
            got = driver.execute_async_script(
                "var cb=arguments[arguments.length-1];"
                " try {"
                "   if (!navigator.clipboard || !navigator.clipboard.readText) { cb(null); return; }"
                "   navigator.clipboard.readText().then(function(t){ cb(t); })"
                "     .catch(function(){ cb(null); });"
                " } catch (e) { cb(null); }")
        except Exception:
            return None
        if not isinstance(got, str):
            return None
        return self._insert_text_matches(got, text)

    def _wait_field_matches(self, driver, el, desired, timeout):
        """v88.16: ждать поллингом, пока поле не совпадёт с desired.

        Большой paste (десятки КБ) тяжёлые редакторы «дожёвывают» с задержкой —
        фиксированные 0.15/0.25 с (v88.15) на 22 КБ давали ложный «не совпал».
        Пока текст в поле продолжает расти, дедлайн продлевается (но не более
        чем на 45 с сверх исходного таймаута; v104.8).
        """
        deadline = time.time() + max(0.5, float(timeout))
        hard_deadline = deadline + 45.0  # v104.8: было +10 с — медленной вставке qwen не хватало
        last_len = -1
        while time.time() < min(deadline, hard_deadline):
            got = self._read_field_text_quick(driver, el)
            if self._insert_text_matches(got, desired):
                return True
            n = len(got or u"")
            if n > last_len:
                last_len = n
                # поле ещё наполняется — продлеваем ожидание (v104.8: 1.5 -> 4.0 с)
                deadline = max(deadline, time.time() + 4.0)
            time.sleep(0.2)
        got = self._read_field_text_quick(driver, el)
        return self._insert_text_matches(got, desired)

    def _dispatch_ctrl_v(self, driver, el):
        """v104.2: Ctrl+V «трастовыми» событиями CDP Input.dispatchKeyEvent
        (modifiers=2 + editing-команда Paste). CDP-события проходят настоящий
        input-пайплайн браузера, поэтому вставка срабатывает и в кастомных
        редакторах, которые синтетический модификатор Selenium игнорируют.
        True — события отправлены; сам факт вставки сверяется снаружи."""
        if not hasattr(driver, "execute_cdp_cmd"):
            return False
        base = {"modifiers": 2, "key": "v", "code": "KeyV",
                "windowsVirtualKeyCode": 86, "nativeVirtualKeyCode": 86}
        try:
            down = dict(base)
            down["type"] = "keyDown"
            down["commands"] = ["Paste"]
            driver.execute_cdp_cmd("Input.dispatchKeyEvent", down)
            up = dict(base)
            up["type"] = "keyUp"
            driver.execute_cdp_cmd("Input.dispatchKeyEvent", up)
            return True
        except Exception as e:
            self._log("CDP Ctrl+V недоступен (%s) — пробую клавиши Selenium" % e)
            return False

    def insert_input_paste_like(self, driver, el, prompt):
        """v88.16: вставка промпта/system «как Ctrl+V», не через value=.

        План А, починен (репорт 23.07: на 22 КБ в поле оказывалось 50 симв.
        и шёл fallback). Шаги:
          1) focus + Ctrl+A + Backspace (очистить поле под полную замену)
          2) положить текст в clipboard И СВЕРИТЬ буфер (_verify_clipboard_text;
             раньше не сверяли — Ctrl+V мог вставить старое содержимое буфера)
          3) вернуть каретку в поле (_focus_input_caret_end, а не просто click)
          4) Ctrl+V (реальные key-события Selenium)
          5) дождаться вставки поллингом (_wait_field_matches): таймаут растёт
             с размером текста — большой paste редактор дожёвывает не мгновенно
          6) при несовпадении — одна повторная попытка Ctrl+V
        True — только если поле РЕАЛЬНО совпало с prompt (whitespace-эквивалент).
        """
        from selenium.webdriver.common.keys import Keys
        prompt = u"" if prompt is None else (prompt if isinstance(prompt, str) else str(prompt))

        def _clear_and_focus():
            try:
                el.click()
            except Exception:
                pass
            try:
                driver.execute_script("arguments[0].focus();", el)
            except Exception:
                pass
            # v104.2: чистим программной подстановкой пустого значения (как это
            # делает сам сайт), а не Ctrl+A/Backspace: кастомный редактор qwen
            # обрабатывал синтетический Ctrl БЕЗ модификатора и вместо очистки
            # печатал буквы в поле (репорт 23.07: «vv»)
            cleared = False
            try:
                self.insert_input(driver, el, u"")
                cleared = not (self._read_field_text_quick(driver, el) or u"").strip()
            except Exception:
                cleared = False
            if not cleared:
                try:
                    el.clear()
                except Exception:
                    pass

        try:
            _clear_and_focus()
            if not prompt:
                return True
            # v104.4: снимок числа вложений в поле ввода ДО вставки — если сайт
            # превратит вставку во вложение, примем это как успех, а не ретрай
            try:
                _att_before = self.count_composer_attachments(driver)
            except Exception:
                _att_before = None
            # клипборд: записать и сверить (до 2 попыток записи)
            clip_ok = False
            for _attempt in (1, 2):
                if not self._set_clipboard_text(driver, prompt):
                    continue
                verified = self._verify_clipboard_text(driver, prompt)
                if verified is False:
                    self._log("clipboard: буфер не совпал с текстом (попытка записи %d/2) — перезаписываю" % _attempt)
                    continue
                # True — буфер точно наш; None — сверить нельзя, пробуем paste
                clip_ok = True
                break
            if not clip_ok:
                self._log("clipboard: не удалось записать буфер — paste-путь пропускаю")
                return False
            # v104.8: таймаут ожидания вставки пропорционален размеру текста.
            # Медленные редакторы (репорт 24.07: qwen) «дожёвывают» большую
            # вставку дольше старого лимита — вставка «доезжала» уже ПОСЛЕ
            # отправки и уходила ВТОРЫМ сообщением.
            wait_s = min(30.0, 2.0 + len(prompt) / 1500.0)
            # v104.2: Ctrl+V шлём в первую очередь «трастовыми» CDP-событиями
            # (настоящий input-пайплайн браузера). Синтетический
            # send_keys(Keys.CONTROL, "v") редактор qwen обрабатывал БЕЗ
            # модификатора: вставки не было, а в поле печаталась буква «v».
            for _try in (1, 2):
                # вернуть фокус И КАРЕТКУ в поле чата (copy мог увести фокус
                # на hidden textarea; просто click() каретку не гарантирует)
                self._focus_input_caret_end(driver, el)
                sent = self._dispatch_ctrl_v(driver, el) if _try == 1 else False
                if not sent:
                    try:
                        from selenium.webdriver.common.action_chains import ActionChains
                        (ActionChains(driver).key_down(Keys.CONTROL)
                         .send_keys("v").key_up(Keys.CONTROL).perform())
                    except Exception:
                        el.send_keys(Keys.CONTROL, "v")
                if self._wait_field_matches(driver, el, prompt, wait_s):
                    return True
                # v104.4: сайт мог превратить вставку во вложение (.txt) — тогда
                # это УСПЕХ: повторный Ctrl+V создал бы ВТОРОЙ файл (репорт 24.07: kimi, 2 шт.)
                try:
                    _att_now = self.count_composer_attachments(driver)
                except Exception:
                    _att_now = None
                if (_att_before is not None and _att_now is not None
                        and _att_now > _att_before):
                    self._insert_became_attachment = True
                    self._log("вставка преобразована сайтом во вложение (карточек в поле: %d) — "
                              "отправляю как вложение, без повторных вставок (v104.4)" % _att_now)
                    return True
                got = self._read_field_text_quick(driver, el)
                self._log("paste-like: после Ctrl+V текст не совпал "
                          "(в поле %d, нужно %d, попытка %d/2)"
                          % (len(got or u""), len(prompt), _try))
                # v104.2: чистим после КАЖДОЙ неудачной попытки (раньше — только после
                # первой): огрызки вроде «v» не должны оставаться в поле и
                # попадать в следующую отправку
                _clear_and_focus()
            return False
        except Exception as e:
            self._log("paste-like insert failed: %s" % e)
            return False

    def insert_input_for_send(self, driver, el, prompt):
        """v104.2: вставка при отправке — ДВА плана (медленная посимвольная
        печать из лестницы отправки УБРАНА по запросу пользователя 23.07:
        она и отправляла сообщение раньше времени — перевод строки в тексте
        набирался как Enter и уходила только первая строка. Печать осталась
        только в живом вводе mirror_input (там она построчная и безопасна).

          план А: безопасная вставка Ctrl+V из буфера обмена
                  (insert_input_paste_like: сверяет буфер и поле, ждёт большие
                  вставки; Ctrl+V шлётся трастовыми CDP-событиями);
          план Б: старый быстрый insert_input сайта (JS) — резерв, чтобы
                  сообщение не потерялось.

        Возвращает "paste" | "insert". В лог сервера всегда пишет явный итог.
        """
        nchars = len(prompt or u"")
        self._insert_became_attachment = False  # v104.4
        if not getattr(self, "PASTE_PLAN_A", True):
            # v104.5: сайт плохо переносит эмуляцию Ctrl+V — без попыток плана А
            self.insert_input(driver, el, prompt)
            self._log("вставка: программный insert_input — %d симв. "
                      "(эмуляция Ctrl+V отключена для этого сайта; v104.5)" % nchars)
            return "insert"
        pasted = False
        try:
            pasted = bool(self.insert_input_paste_like(driver, el, prompt))
        except Exception as e:
            self._log("вставка: Ctrl+V не удался (%s)" % e)
            pasted = False
        if pasted:
            self._log("вставка: Ctrl+V (paste) OK — %d симв." % nchars)
            return "paste"
        # план Б: быстрый программный insert_input сайта. Поле к этому
        # моменту очищено (insert_input_paste_like чистит после каждой
        # неудачной попытки) — огрызки Ctrl+V («v») в сообщение не попадут.
        self.insert_input(driver, el, prompt)
        self._log("вставка: быстрый insert_input (план Б) — %d симв." % nchars)
        return "insert"

    def _read_input_text(self, driver, el):
        """Текущий текст поля ввода (textarea/input/contenteditable)."""
        try:
            val = driver.execute_script(
                "var e=arguments[0];"
                " if (!e) return '';"
                " var t=(e.tagName||'').toUpperCase();"
                " if (t==='TEXTAREA' || t==='INPUT') return e.value || '';"
                " return e.innerText || e.textContent || '';",
                el)
        except Exception:
            return u""
        return val if isinstance(val, str) else (u"" if val is None else str(val))

    def _focus_input_caret_end(self, driver, el):
        """Фокус в поле и каретка в конец — чтобы send_keys дописывал, а не писал в середину."""
        try:
            driver.execute_script(
                "var el=arguments[0]; if(!el) return;"
                " try { el.focus(); } catch(e) {}"
                " try {"
                "   var t=(el.tagName||'').toUpperCase();"
                "   if (t==='TEXTAREA' || t==='INPUT') {"
                "     var n=(el.value||'').length;"
                "     if (el.setSelectionRange) el.setSelectionRange(n, n);"
                "     return;"
                "   }"
                "   var range=document.createRange();"
                "   range.selectNodeContents(el);"
                "   range.collapse(false);"
                "   var sel=window.getSelection();"
                "   sel.removeAllRanges();"
                "   sel.addRange(range);"
                " } catch(e) {}",
                el)
        except Exception:
            try:
                el.click()
            except Exception:
                pass

    def pop_rate_limit_network_status(self):
        """v104.12: HTTP 429/5xx чат-эндпоинта из сетевого монитора (одноразово).

        Мониторы лежат в классовых атрибутах _monitor конкретных парсеров
        (qwen/kimi/AI Studio); у DeepSeek монитора нет — вернётся None, и
        детект лимита сработает только по текстовым маркерам."""
        mon = getattr(type(self), "_monitor", None)
        if mon is None:
            return None
        try:
            return mon.pop_http_error()
        except Exception:
            return None

    def _type_text_soft_newlines(self, el, s):
        """v104.9: набрать текст клавишами, но перевод строки — Shift+Enter.

        send_keys строки с "\\n" нажимает ГОЛЫЙ Enter, а для чат-полей это
        ОТПРАВКА (репорт 24.07: Ctrl+V многострочного текста в панель —
        зеркало напечатало его на сайте, и на первом же переводе строки
        сообщение ушло само). Shift+Enter на всех наших сайтах вставляет
        мягкий перенос без отправки."""
        from selenium.webdriver.common.keys import Keys
        s = u"" if s is None else s
        parts = s.replace(u"\r\n", u"\n").replace(u"\r", u"\n").split(u"\n")
        for idx, part in enumerate(parts):
            if idx > 0:
                el.send_keys(Keys.SHIFT, Keys.ENTER)
            i = 0
            step = 48
            while i < len(part):
                el.send_keys(part[i:i + step])
                i += step

    def _mirror_type_human(self, driver, el, desired):
        """v88.14: довести поле до desired КЛАВИШАМИ, без insert_input/value=.

        Человек печатает в Godot — на сайте должны идти события набора
        (send_keys), а не программная подстановка всего текста.
        Алгоритм: общий префикс → BACKSPACE лишнего хвоста → send_keys нового
        хвоста. Selenium send_keys(string) шлёт посимвольные key-события.
        """
        from selenium.webdriver.common.keys import Keys

        desired = desired if desired is not None else u""
        if not isinstance(desired, str):
            desired = str(desired)

        current = self._read_input_text(driver, el)
        if current == desired:
            return True

        n = 0
        lim = min(len(current), len(desired))
        while n < lim and current[n] == desired[n]:
            n += 1
        back = len(current) - n
        tail = desired[n:]

        self._focus_input_caret_end(driver, el)

        # Слишком длинный «чужой» хвост — select-all + набрать заново (клавишами)
        if back > 80 and n < 8:
            try:
                el.send_keys(Keys.CONTROL, "a")
                el.send_keys(Keys.BACKSPACE)
            except Exception:
                if current:
                    el.send_keys(Keys.BACKSPACE * min(len(current), 500))
            tail = desired
            back = 0

        if back > 0:
            left = back
            while left > 0:
                chunk = 40 if left > 40 else left
                el.send_keys(Keys.BACKSPACE * chunk)
                left -= chunk

        if tail:
            # v104.9: переводы строки — Shift+Enter, иначе сайт отправит сообщение
            self._type_text_soft_newlines(el, tail)

        got = self._read_input_text(driver, el)
        if got == desired or self._insert_text_matches(got, desired):
            return True
        try:
            self._focus_input_caret_end(driver, el)
            el.send_keys(Keys.CONTROL, "a")
            el.send_keys(Keys.BACKSPACE)
            if desired:
                # v104.9: переводы строки — Shift+Enter, иначе сайт отправит сообщение
                self._type_text_soft_newlines(el, desired)
        except Exception:
            return False
        got2 = self._read_input_text(driver, el)
        return got2 == desired or self._insert_text_matches(got2, desired)

    def mirror_input(self, driver, text, prefer_url=None):
        """v88.14: живой ввод — набрать text в поле сайта КАК С КЛАВИАТУРЫ,
        без submit (см. live_input.py).

        Раньше (v88.11) вызывался insert_input() (JS value=/insertText пачкой) —
        для сайта это выглядело как программная подстановка, хотя текст
        набирал человек в Godot. Теперь diff + send_keys (BACKSPACE/символы).

        Быстрый best-effort: одна попытка find_input (без ожидания 45 с).
        True — поле приведено к text (или whitespace-эквиваленту).
        """
        try:
            self.switch_to_site_window(driver, prefer_url=prefer_url)
        except Exception:
            pass
        try:
            el = self.find_input(driver)
        except Exception:
            el = None
        if not el:
            return False
        text = text if text is not None else u""
        try:
            ok = bool(self._mirror_type_human(driver, el, text))
        except Exception:
            ok = False
        if ok:
            return True
        # v105: сайтам с жёсткой антибот-защитой программная вставка запрещена
        # (ALLOW_MIRROR_JS_FALLBACK = False): она даёт события с
        # isTrusted == false, и не разово — зеркало зовётся каждые ~0.35 с, а
        # фолбэк пробуется заново при каждом провале печати. Живой ввод молча
        # выключается (live_input поймёт False как no_input_field), отправка
        # самого промпта при этом не затрагивается.
        if not self.ALLOW_MIRROR_JS_FALLBACK:
            if not getattr(self, "_mirror_no_js_logged", False):
                self._mirror_no_js_logged = True
                self._log("живой ввод: клавишная печать не сработала, а программная "
                          "вставка для этого сайта запрещена — зеркалирование "
                          "выключено (v105)")
            return False
        # v104.10: клавишная печать не привела поле к нужному тексту (репорт
        # 24.07: редактор qwen игнорирует синтетический набор send_keys) —
        # фолбэк: программная вставка сайта (тот же путь, что план Б
        # отправки, который на qwen работает). Живой ввод лучше программный,
        # чем мёртвый.
        try:
            self.insert_input(driver, el, text)
            got = self._read_input_text(driver, el)
            ok = (got == text) or self._insert_text_matches(got, text)
        except Exception:
            ok = False
        if ok and not getattr(self, "_mirror_js_fallback_logged", False):
            self._mirror_js_fallback_logged = True
            self._log("живой ввод: клавишная печать не сработала — переключился на "
                      "программную вставку для этого сайта (v104.10)")
        return ok

    def _maybe_harden_background_tab(self, driver):
        """v105: ставит спуф видимости, только если он этому сайту нужен.

        Решение: сначала NEEDS_VISIBILITY_SPOOF парсера (если задан), иначе
        флаг сайта из реестра по адресу текущей вкладки. Неизвестный сайт —
        не ставим (см. sites.needs_visibility_spoof)."""
        want = self.NEEDS_VISIBILITY_SPOOF
        if want is None:
            url = ""
            try:
                url = driver.current_url or ""
            except Exception:
                url = ""
            try:
                from sites import needs_visibility_spoof
                want = needs_visibility_spoof(url=url)
            except Exception:
                # Реестр недоступен — ведём себя как раньше, чтобы не сломать
                # чтение ответа: лучше лишний след, чем недорисованный DOM.
                want = True
        if not want:
            return
        try:
            from browser_manager import harden_background_tab
            harden_background_tab(driver)
        except Exception as e:
            self._log("не удалось применить спуф видимости: %s" % e)

    def _type_attachment_note(self, driver, el):
        """v105: дописать короткую подпись к сообщению, ушедшему во вложение.

        Печатаем КЛАВИШАМИ (send_keys), а не через insert_input: программная
        подстановка value= у сайтов с карточкой файла может затереть само
        вложение, а клавиши просто набирают текст в пустое тело сообщения.
        Подпись обязана быть ОДНОЙ строкой без переводов: Enter отправил бы
        сообщение раньше времени.

        Ошибки глушим: подпись — улучшение, а не условие отправки. Не набралась —
        уйдёт как раньше, одним файлом.
        """
        note = (self.ATTACHMENT_NOTE or u"").replace(u"\r", u" ").replace(u"\n", u" ").strip()
        if not note:
            return
        try:
            self._focus_input_caret_end(driver, el)
        except Exception:
            pass
        try:
            el.send_keys(note)
        except Exception as e:
            self._log("подпись к вложению не набралась (%s) — отправляю только файл" % e)
            return
        self._log("к вложению дописана подпись (%d симв.): модель получит явное "
                  "указание прочитать файл (v105)" % len(note))

    def try_regenerate(self, driver):
        """v87.9: нажать у ПОСЛЕДНЕГО ответа кнопку «Сгенерировать заново»,
        если сайт её показывает (сервер сайта сбоил, генерация оборвалась или
        не началась). Возвращает True, если кнопка найдена и нажата — тогда
        общий конвейер ждёт ответ заново. По умолчанию сайт этого не умеет."""
        return False

    def _log(self, msg):
        print("[%s] %s" % (self.LOG_TAG, msg))

    def switch_to_site_window(self, driver, prefer_url=None):
        """Переключается на вкладку своего сайта.

        v54: приоритет выбора вкладки:
          1) вкладка с ТОЧНЫМ адресом prefer_url (адрес текущего чата);
          2) ТЕКУЩАЯ вкладка, если она уже на нужном сайте;
          3) первая попавшаяся вкладка сайта (старое поведение).
        Раньше всегда бралась первая попавшаяся — при двух открытых вкладках
        одного сайта агент печатал в ЧУЖОЙ (старый) чат."""
        if not self.WINDOW_URL_MATCH:
            return

        def _path(u):
            return (u or "").split("://", 1)[-1].split("?", 1)[0].split("#", 1)[0].rstrip("/")

        def _cur_url():
            try:
                return driver.current_url or ""
            except WebDriverException:
                return ""

        cur = _cur_url()
        if prefer_url:
            want = _path(prefer_url)
            if want and _path(cur) == want:
                return
            if want:
                try:
                    cur_handle = None
                    try:
                        cur_handle = driver.current_window_handle
                    except WebDriverException:
                        pass
                    for handle in driver.window_handles:
                        driver.switch_to.window(handle)
                        if _path(driver.current_url or "") == want:
                            return
                    if cur_handle is not None:
                        driver.switch_to.window(cur_handle)
                except WebDriverException:
                    pass
                cur = _cur_url()
        # Текущая вкладка уже на нужном сайте — остаёмся на ней (не прыгаем
        # на первую попавшуюся вкладку с тем же доменом — там может быть ДРУГОЙ чат).
        if self.WINDOW_URL_MATCH in cur:
            return
        try:
            for handle in driver.window_handles:
                driver.switch_to.window(handle)
                if self.WINDOW_URL_MATCH in (driver.current_url or ""):
                    return
        except WebDriverException:
            pass

    def wait_for_new_answer(self, driver, initial_count, timeout=None,
                            quiet_period=None, hard_quiet_period=None,
                            poll_interval=None, post_quiet_grace=None,
                            progress_cb=None, cancel_cb=None, baseline=None):
        """Ждёт новый ответ модели и возвращает результат extract_answer().
        Завершение — стабилизация длины текста ответа + проверка целостности
        JSON действия; всё через методы наследника.

        v86.10 (шаг 4 плана «улучшение парсера»): конвейер ожидания
        переписан как явная состояние-машина вместо пяти самостоятельных
        вложенных while-циклов, каждый со своим расчётом таймаута. Порядок
        проверок и ВСЕ сообщения об ошибках сохранены 1-в-1 — это чистый
        рефакторинг структуры, а не изменение поведения. Таблица переходов:

            WAIT_NEW_MESSAGE -> WAIT_FIRST_TEXT -> STABILIZE -> VERIFY_COMPLETE -> DONE
                                                        ^               |
                                                        |               v
                                                        +----- ANTI_STALE
                                            (VERIFY_COMPLETE прочитал ответ,
                                             который был на странице ещё ДО
                                             отправки — ждём настоящий новый)

        Из любого состояния — TimeoutError по общему дедлайну `start + timeout`.
        Сторожевой таймер (`_try_salvage`, см. ниже) проверяется во всех
        состояниях одинаково и может вернуть результат в обход всего конвейера.
        """
        timeout = self.TIMEOUT if timeout is None else timeout
        quiet_period = self.QUIET_PERIOD if quiet_period is None else quiet_period
        hard_quiet_period = self.HARD_QUIET_PERIOD if hard_quiet_period is None else hard_quiet_period
        poll_interval = self.POLL_INTERVAL if poll_interval is None else poll_interval
        post_quiet_grace = self.POST_QUIET_GRACE if post_quiet_grace is None else post_quiet_grace
        start = time.time()

        def _deadline_hit():
            # v86.10: раньше каждый из пяти циклов сам писал
            # "time.time() - start < timeout" -- при добавлении нового цикла
            # легко было перепутать "<" и ">=" (так уже бывало в истории правок).
            # Теперь дедлайн считается в одном месте.
            return time.time() - start >= timeout

        def _report(phase, chars=0, preview=None, stream=None):
            # Кнопка «Стоп»: _report вызывается на КАЖДОЙ итерации всех фаз
            # ожидания — единая точка проверки отмены.
            if cancel_cb is not None and cancel_cb():
                raise ParserCancelled("остановлено пользователем")
            # Живая трансляция: снимок состояния уходит в main.py -> /chat/progress.
            if progress_cb is None:
                return
            try:
                progress_cb({
                    "phase": phase,
                    "chars": int(chars or 0),
                    "elapsed": int(time.time() - start),
                    "preview": preview or "",
                    "stream": stream or "",
                })
            except Exception:
                pass

        # СТОРОЖЕВОЙ ТАИМЕР: даже если счётчик ответов или длина «сломались»
        # (у «думающих» моделей другая разметка ответа, сайт обновил DOM
        # и т.п.), раз в ~20 с читаем ответ целиком через extract_answer;
        # если он ОТЛИЧАЕтССЙ от снятого до отправки (JSON действия
        # сбалансирован), генерация не идёт и текст не меняется два замера
        # подряд — возвращаем его как результат, не дожидаясь зависшего
        # основного ожидания. Это лечит «ответ на сайте есть, а агент
        # пишет „модель думает…“ бесконечно».
        # v88.12: базовый снимок «что было ДО отправки» больше НЕ читается здесь
        # полным extract_answer: у qwen тот блокировался на весь цикл генерации
        # (перечитывания «высота блока намекает…» v86.27, до 240 с) и в итоге
        # записывал в снимок уже НОВЫЙ ответ (через сетевой фолбэк v88.6) —
        # после чего сторожевой таймер отбрасывал настоящий ответ как «старый»
        # до общего таймаута, а панель бесконечно показывала «модель думает…».
        # Теперь конвейер отправки передаёт сюда снимок, снятый СТРОГО ДО
        # submit(); без него берём быстрый extract_answer_snapshot (без циклов
        # ожидания докачки).
        _base = (baseline if baseline is not None
                 else (self.extract_answer_snapshot(driver) or {}))
        _baseline_sig = (_base.get("text") or "") + "\x00" + (_base.get("actionRaw") or "")
        _salv = {"ts": time.time(), "sig": None}
        _diag = {"ts": time.time()}
        # v56: снимок «живого» текста ПОСЛЕДНЕГО блока до отправки — пока модель
        # «думает» (генерация уже идёт, но новый блок ответа в DOM ещё не появился),
        # answer_len/answer_preview/answer_stream у некоторых сайтов (DeepSeek) читают
        # ПОСЛЕДНИЙ существующий блок — это ещё Старый ответ. Не транслируем его в панель
        # как «живую генерацию», пока не увидим либо рост счётчика реплик, либо текст,
        # отличный от этого снимка.
        try:
            _baseline_stream_txt = self.answer_stream(driver) or ""
        except Exception:
            _baseline_stream_txt = ""

        def _try_salvage():
            if time.time() - _salv["ts"] < 20.0:
                return None
            _salv["ts"] = time.time()
            r = self.extract_answer(driver) or {}
            raw = r.get("actionRaw")
            sig = (r.get("text") or "") + "\x00" + (raw or "")
            if not sig.replace("\x00", "").strip():
                _salv["sig"] = None
                return None
            # v88.12: сетевой монитор подтверждает, что это ответ именно на НАШ
            # запрос (новый POST после submit) и стрим завершён — принимаем
            # СРАЗУ: без сравнения с базовым снимком (тот мог случайно
            # захватить уже новый ответ) и без второго подтверждающего замера
            # через 20 с. Целостность JSON действия проверяем как и раньше.
            try:
                _net_ok = bool(self.net_answer_ready(driver))
            except Exception:
                _net_ok = False
            if _net_ok and (raw is None or _looks_json_balanced(
                    _extract_json_object(_strip_code_fences(raw)))):
                self._log("сторожевой таймер: сеть подтвердила готовый НОВЫЙ ответ — "
                          "забираю его сразу (v88.12).")
                return r
            if (sig == _baseline_sig or sig in getattr(self, "_returned_sigs", ())
                    or self.is_generating(driver)):
                _salv["sig"] = None
                return None
            if raw is not None and not _looks_json_balanced(
                    _extract_json_object(_strip_code_fences(raw))):
                _salv["sig"] = None
                return None
            if _salv["sig"] == sig:
                self._log("сторожевой таймер: готовый ответ найден на странице — "
                          "забираю его в обход зависшего ожидания.")
                return r
            _salv["sig"] = sig
            return None

        def _maybe_diag(stage):
            # Диагностика в лог сервера раз в 30 с — если ожидание опять
            # зависнет, по этим строкам будет видно, что иденно сломалось.
            if time.time() - _diag["ts"] < 30.0:
                return
            _diag["ts"] = time.time()
            try:
                self._log("жду ответ [%s]: answers=%s (было %s), len=%s, generating=%s"
                          % (stage, self.count_answers(driver), initial_count,
                             self.answer_len(driver), self.is_generating(driver)))
            except Exception:
                pass

        def _sig_of(r):
            return (((r or {}).get("text") or "") + "\x00" + ((r or {}).get("actionRaw") or ""))

        def _is_stale(r):
            s = _sig_of(r)
            if not s.replace("\x00", "").strip():
                return False
            # v53: счётчик реплик может УМЕНьШАТЬСя (сайт сворачивает/перестраивает
            # DOM; у DeepSeek наблюдали answers=2 (было 3)) — поэтому «новых реплик
            # нет» проверяем как «счётчик НЕ ВОСОСЛ», а не «равен исходному».
            if self.count_answers(driver) > initial_count:
                return False
            # После перестройки DOM последним блоком может оказаться и более старый
            # ответ, не совпадающий со снимком до отправки, — ловим его по памяти
            # ранее возвращённых ответов (_returned_sigs).
            return s == _baseline_sig or s in getattr(self, "_returned_sigs", ())

        # Общее изменяемое состояние конвейера — общий словарь вместо
        # раскиданных по функции локальных переменных, чтобы каждое
        # состояние-обработчик ниже могло читать/писать его через замыкание.
        st = {
            "preview_txt": "",
            "stream_txt": "",
            "phase_txt": "пишет ответ…",
            "last_preview_ts": 0.0,
            "last_length": -1,
            "quiet_since": None,
            "length_only_quiet_since": None,
            "revealed": False,  # v56: True, когда на странице виден ДЕЙСТВИТЕЛЬНО новый текст
            "result": None,
        }

        ST_WAIT_NEW_MESSAGE = "wait_new_message"
        ST_WAIT_FIRST_TEXT = "wait_first_text"
        ST_STABILIZE = "stabilize"
        ST_VERIFY_COMPLETE = "verify_complete"
        ST_ANTI_STALE = "anti_stale"
        ST_DONE = "done"

        def _state_wait_new_message():
            # 1) ждём появления нового ответа/реплики модели.
            # важно: сравниваем с initial_count на Неравенство (а не только на рост),
            # потому что сайт иногда перестраивает DOM так, что старый блок удаляется
            # раньше, чем появится новый (счётчик временно уменьшается), и строгое
            # "только больше" никогда не срабатывало и ждало сторожевого таймера (~20 с)
            # вместо того, чтобы сразу заметить изменившийся счётчик. Аналогично выходим
            # раньше, если генерация уже идёт — это уже достаточный сигнал, что новый ответ
            # начался, даже если счётчик пока не изменился.
            while not _deadline_hit():
                if self.count_answers(driver) != initial_count or self.is_generating(driver):
                    return ST_WAIT_FIRST_TEXT
                got = _try_salvage()
                if got is not None:
                    st["result"] = got
                    return ST_DONE
                _maybe_diag("жду начала ответа")
                _report(self.START_PHASE)
                time.sleep(poll_interval)
            raise TimeoutError("Новый ответ модели не появился.")

        def _state_wait_first_text():
            # 2) ждём начала генерации ИЛИ первого текста ответа
            while not _deadline_hit():
                if self.answer_len(driver) > 0 or self.is_generating(driver):
                    return ST_STABILIZE
                got = _try_salvage()
                if got is not None:
                    st["result"] = got
                    return ST_DONE
                _maybe_diag("жду первый текст")
                _report("модель думает…")
                time.sleep(poll_interval)
            # Как и в оригинале: эта фаза не бросает TimeoutError сама — если
            # общий дедлайн истёк именно тут, STABILIZE увидит это на первой
            # же проверке и бросит тот же TimeoutError, что и раньше.
            return ST_STABILIZE

        def _state_stabilize():
            # 3) стабилизация текста + живая трансляция прогресса
            while not _deadline_hit():
                length = self.answer_len(driver)   # длина тОЛько ответа, без «мыслей»
                generating = self.is_generating(driver)
                now = time.time()
                if length == st["last_length"]:
                    if st["length_only_quiet_since"] is None:
                        st["length_only_quiet_since"] = now
                    if not generating:
                        if st["quiet_since"] is None:
                            st["quiet_since"] = now
                    else:
                        st["quiet_since"] = None
                else:
                    st["quiet_since"] = None
                    st["length_only_quiet_since"] = None
                if length > 0:
                    # v56: пока не увидели рост счётчика реплик или текст, отличный от
                    # того, что было ДО отправки — это ещё Старый ответ (модель «думает»,
                    # генерация уже идёт, но новый блок в DOM не появился). Сравниваем со
                    # свежим текстом (а не с закешированным 1 раз/сек preview_txt/stream_txt
                    # ниже), иначе сам момент перехода мог бы на мгновение показать в ленте
                    # ещё старый кеш.
                    if not st["revealed"]:
                        try:
                            _live_now = self.answer_stream(driver) or ""
                        except Exception:
                            _live_now = st["stream_txt"]
                        st["revealed"] = (self.count_answers(driver) > initial_count
                                          or _live_now != _baseline_stream_txt)
                        if st["revealed"]:
                            st["stream_txt"] = _live_now
                            st["preview_txt"] = self.answer_preview(driver)
                            st["last_preview_ts"] = now
                    if st["revealed"] and now - st["last_preview_ts"] >= 1.0:
                        st["preview_txt"] = self.answer_preview(driver)
                        st["stream_txt"] = self.answer_stream(driver)
                        st["last_preview_ts"] = now
                    # v86.8: если в потоке уже виден служебный маркер конца ответа — модель
                    # сама сообщила, что дописала: выходим из цикла стабилизации сразу, ещё до
                    # истечения quiet_period/hard_quiet_period. VERIFY_COMPLETE всё равно ещё раз
                    # проверит is_generating/JSON/пустоту, поэтому ранний выход ничего не пропускает.
                    if st["revealed"] and _has_done_marker(st["stream_txt"]):
                        self._log("маркер ===DONE=== найден в потоке ответа — завершаю ожидание досрочно вместо тихого периода.")
                        break
                    if st["revealed"]:
                        activity = self.get_live_activity(driver) or {}
                        if activity.get("code"):
                            lang = activity.get("lang") or ""
                            if lang == "agent_action":
                                st["phase_txt"] = "готовит действие для проекта…"
                            elif lang:
                                st["phase_txt"] = "пишет код (" + lang + ")…"
                            else:
                                st["phase_txt"] = "пишет код…"
                        else:
                            st["phase_txt"] = "пишет ответ…"
                        _report("модель " + st["phase_txt"], chars=length, preview=st["preview_txt"], stream=st["stream_txt"])
                    else:
                        _report("модель думает…")
                got = _try_salvage()
                if got is not None:
                    st["result"] = got
                    return ST_DONE
                _maybe_diag("стабилизация")
                # ВАЖНО: не завершаем, пока в ОТВЕТЕ нет ни одного символа.
                if length > 0:
                    if st["quiet_since"] is not None and now - st["quiet_since"] >= quiet_period:
                        break
                    if st["length_only_quiet_since"] is not None and now - st["length_only_quiet_since"] >= hard_quiet_period:
                        break
                st["last_length"] = length
                time.sleep(poll_interval)
            else:
                raise TimeoutError("Генерация не завершилась вовремя.")

            # v56: если настоящий новый ответ так и не появился в DOM к моменту
            # выхода из цикла стабилизации (например, долгое «думанье» дотянулось
            # до hard_quiet_period на старом тексте), preview_txt/stream_txt всё ещё содержат
            # СтАРый ответ — обнуляем их, чтобы он Не утёк в грейс-период.
            if not st["revealed"]:
                st["preview_txt"] = ""
                st["stream_txt"] = ""
            return ST_VERIFY_COMPLETE

        def _state_verify_complete():
            # 4) защита от «ложного завершения»: обрыв JSON / пустой ответ /
            #    генерация ещё идёт.
            grace_start = time.time()
            _report("проверяю, что ответ дописан", chars=max(st["last_length"], 0),
                    preview=st["preview_txt"], stream=st["stream_txt"])
            result = self.extract_answer(driver)
            empty_grace = max(post_quiet_grace, 90.0)
            while True:
                raw = (result or {}).get("actionRaw")
                text = (result or {}).get("text") or ""
                cur_len = self.answer_len(driver)
                still_generating = self.is_generating(driver)
                if _deadline_hit():
                    raise TimeoutError("Генерация не завершилась вовремя.")
                action_incomplete = raw is not None and not _looks_json_balanced(
                    _extract_json_object(_strip_code_fences(raw)))
                answer_empty = (not text.strip()) and (raw is None)
                if (not still_generating) and cur_len == st["last_length"] and (not action_incomplete) and (not answer_empty):
                    break
                if still_generating:
                    # v87.9: генерация ЕЩЁ ИДЁТ (модель долго «думает» или дописывает
                    # длинный ответ) — грейс-период НЕ расходуем, а отсчитываем заново:
                    # ждём конца генерации вплоть до общего дедлайна. Раньше «думанье»
                    # дольше empty_grace (90 с) обрывало ожидание именно здесь, и в чат
                    # уходил ПУСТОЙ ответ, хотя модель в итоге отвечала (репорт тестера).
                    grace_start = time.time()
                limit = empty_grace if (answer_empty or still_generating) else post_quiet_grace
                if time.time() - grace_start >= limit:
                    break
                time.sleep(0.4)
                result = self.extract_answer(driver)
                st["last_length"] = cur_len
                _report("проверяю, что ответ дописан", chars=max(cur_len, 0),
                        preview=st["preview_txt"], stream=st["stream_txt"])
            # 5) v51: АНТИ-ДУБЛЬ старого ответа. Если «стабилизировавшийся» результат
            # побайтово совпадает с последним ответом модели, снятым ДО отправки
            # сообщения, и НОВых реплик модели на странице не появилось — значит,
            # прочитан СтАРый ответ (счётчик реплик «мигнул» при перестройке DOM,
            # или модель долго думает, не создав новый блок). такой результат
            # возвращать нельзя — ждём настоящий новый ответ до общего таймаута
            # (передаём эстафету ANTI_STALE).
            st["result"] = result
            if _is_stale(result):
                return ST_ANTI_STALE
            return ST_DONE

        def _state_anti_stale():
            result = st["result"]
            stale_logged = False
            while _is_stale(result):
                if _deadline_hit():
                    raise TimeoutError("Модель не дала НОВЫЙ ответ: на странице только сообщение, "
                                       "которое было там ещё до отправки (дубль не возвращаю).")
                if not stale_logged:
                    self._log("анти-дубль: прочитан ТОТ ЖЕ ответ, что был до отправки, "
                              "новых реплик модели нет — жду настоящий новый ответ.")
                    stale_logged = True
                _report("модель ещё думает…")
                got = _try_salvage()
                if got is not None:
                    st["result"] = got
                    return ST_DONE
                time.sleep(max(poll_interval, 0.25))
                cur = self.extract_answer(driver) or {}
                if _sig_of(cur) == _sig_of(result):
                    continue
                # Текст начал меняться — пошёл настоящий ответ, ждём стабилизации заново.
                stable_since = None
                last_len = -1
                while not _deadline_hit():
                    ln = self.answer_len(driver)
                    now2 = time.time()
                    if ln == last_len and ln > 0 and not self.is_generating(driver):
                        if stable_since is None:
                            stable_since = now2
                        if now2 - stable_since >= quiet_period:
                            break
                    else:
                        stable_since = None
                    _report("модель пишет ответ…", chars=max(ln, 0))
                    last_len = ln
                    time.sleep(poll_interval)
                else:
                    raise TimeoutError("Генерация не завершилась вовремя.")
                st["last_length"] = last_len
                result = self.extract_answer(driver)
            st["result"] = result
            return ST_VERIFY_COMPLETE

        _STATE_HANDLERS = {
            ST_WAIT_NEW_MESSAGE: _state_wait_new_message,
            ST_WAIT_FIRST_TEXT: _state_wait_first_text,
            ST_STABILIZE: _state_stabilize,
            ST_VERIFY_COMPLETE: _state_verify_complete,
            ST_ANTI_STALE: _state_anti_stale,
        }
        state = ST_WAIT_NEW_MESSAGE
        while state != ST_DONE:
            state = _STATE_HANDLERS[state]()
        if _deadline_hit():
            raise TimeoutError("Генерация не завершилась вовремя.")
        return st["result"]
    def extract_answer_robust(self, driver, retries=3, delay=1.5):
        """ПЛАН Б: многоуровневое извлечение ответа.
          1) основной парсер наследника (форматирование + agent_action);
          2) грубый фолбэк наследника — текст без оформления лучше пустоты;
          3) пауза и повтор с нуля (DOM мог перерисоваться во время чтения)."""
        result = None
        for attempt in range(retries):
            result = self.extract_answer(driver) or {}
            text = (result.get("text") or "").strip()
            if text or result.get("actionRaw") is not None:
                if attempt > 0:
                    self._log("План Б: ответ прочитан с попытки %d." % (attempt + 1))
                return result
            raw = self.extract_raw_fallback(driver) or {}
            raw_text = (raw.get("text") or "").strip()
            if raw_text or raw.get("actionRaw") is not None:
                self._log("План Б: основной парсер дал пустоту — использую грубый фолбэк.")
                return {"text": _escape_bbcode_py(raw_text), "actionRaw": raw.get("actionRaw"), "error": None}
            if attempt < retries - 1:
                self._log("Пустой ответ (попытка %d/%d) — жду %s с и читаю заново." % (attempt + 1, retries, delay))
                time.sleep(delay)
        return result or {"text": "", "actionRaw": None, "error": "extraction failed"}

    def _input_diagnostics(self, driver):
        """v88.7: краткая сводка о странице для ошибки «Поле ввода не найдено»:
        по ней видно, ЧТО именно открыто вместо чата (логин/капча/пустая
        вкладка/недогруженная страница) без повторного воспроизведения."""
        try:
            info = driver.execute_script(
                "return {href: location.href, state: document.readyState,"
                " ta: document.querySelectorAll('textarea').length,"
                " ce: document.querySelectorAll('[contenteditable=\"true\"]').length,"
                " fr: document.querySelectorAll('iframe').length,"
                " head: (document.body ? (document.body.innerText || '').slice(0, 120) : '')};")
        except Exception as e:
            return "диагностика недоступна (%r)" % (e,)
        if not isinstance(info, dict):
            return "диагностика недоступна"
        return ("url=%s, readyState=%s, textarea=%s, contenteditable=%s, "
                "iframe=%s, начало_текста=%r" % (
                    info.get("href"), info.get("state"), info.get("ta"),
                    info.get("ce"), info.get("fr"),
                    (info.get("head") or "").strip()[:120]))

    def _wait_for_input(self, driver, retries, cancel_cb=None):
        """v88.7: сначала быстрые попытки (как раньше), затем терпеливое
        ожидание до INPUT_WAIT_TIMEOUT — недогруженная страница больше не
        валит отправку мгновенным «Поле ввода не найдено»."""
        el = None
        for _ in range(max(1, int(retries))):
            try:
                el = self.find_input(driver)
            except Exception:
                el = None
            if el:
                return el
            time.sleep(0.5)
        self._log("поле ввода не найдено сразу — жду загрузку страницы до %.0f с (v88.7)."
                  % float(self.INPUT_WAIT_TIMEOUT))
        deadline = time.time() + float(self.INPUT_WAIT_TIMEOUT)
        while time.time() < deadline:
            if cancel_cb is not None and cancel_cb():
                raise ParserCancelled("остановлено пользователем")
            try:
                el = self.find_input(driver)
            except Exception:
                el = None
            if el:
                self._log("поле ввода появилось после ожидания — продолжаю отправку.")
                return el
            time.sleep(0.5)
        raise Exception("Поле ввода не найдено (%s). Страница: %s"
                        % (self.LOG_TAG, self._input_diagnostics(driver)))

    def send_message_and_get_response(self, driver, prompt, input_retries=None, progress_cb=None, cancel_cb=None, prefer_url=None):
        """Общий конвейер «промпт -> ответ» для любого сайта."""
        retries = input_retries or self.INPUT_RETRIES
        # v54: prefer_url — адрес страницы ТЕКУЩЕГО чата: печатаем именно в его
        # вкладку, а не в первую попавшуюся вкладку этого сайта.
        self.switch_to_site_window(driver, prefer_url=prefer_url)
        self._maybe_harden_background_tab(driver)
        # v80-wait-before-send: НЕ отправляем новое сообщение, пока модель ещё
        # пишет предыдущий ответ (частый случай — быстрые шаги плана): иначе
        # отправка молча теряется, а ожидание принимает ЕЩЁ ПЕЧАТАЮЩЕЕСЯ старое
        # сообщение за ответ на новый промпт — и настоящий последний ответ
        # остаётся непрочитанным.
        _busy_start = time.time()
        _busy_logged = False
        while time.time() - _busy_start < 240.0:
            if not self.is_generating(driver):
                break
            if not _busy_logged:
                self._log("модель ещё дописывает предыдущий ответ — жду его конца перед отправкой нового сообщения.")
                _busy_logged = True
            if cancel_cb is not None and cancel_cb():
                raise ParserCancelled("остановлено пользователем")
            time.sleep(0.5)
        else:
            raise TimeoutError("Предыдущий ответ не завершился за 240 с; новое сообщение не отправлено.")
        if _busy_logged:
            time.sleep(1.5)  # даём странице дописать DOM до конца
        # v88.7: ожидание поля вынесено в _wait_for_input (до 45 с + диагностика)
        el = self._wait_for_input(driver, retries, cancel_cb=cancel_cb)
        inserted = False
        try:
            _att_base = self.count_composer_attachments(driver)  # v104.4
        except Exception:
            _att_base = None
        _mismatch_val = None  # v88.4: последний НЕСОВПАВШИЙ текст поля
        for _ in range(retries):
            try:
                _ins_mode = self.insert_input_for_send(driver, el, prompt)
                # _ins_mode: "paste" (Ctrl+V) или "insert" (старый метод сайта)
                time.sleep(0.2)
                # v104.4: текст уехал во вложение — поле и НЕ ДОЛЖНО совпасть
                if getattr(self, "_insert_became_attachment", False):
                    inserted = True
                    break
                # v86.7: у contenteditable-полей (див вместо textarea у многих
                # сайтов) нет .value — проверяем и innerText/textContent, иначе
                # удачная вставка считалась провалом («не удалось вставить текст»).
                _val = driver.execute_script(
                    "var e=arguments[0];var t=(e.tagName||'').toUpperCase();"
                    "if(t==='TEXTAREA'||t==='INPUT'){return e.value||'';}"
                    "return e.innerText||e.textContent||'';", el)
                if (_val or "").strip():
                    # v88.4: сверяем текст поля с отправляемым промптом — защита
                    # от отправки «не того сообщения» (обрезанная вставка,
                    # остатки старого текста в поле).
                    if self._insert_text_matches(_val, prompt):
                        inserted = True
                        _mismatch_val = None
                        break
                # Late file conversion can leave the composer completely empty.
                try:
                    _att_now = self.count_composer_attachments(driver)
                except Exception:
                    _att_now = None
                if (_att_base is not None and _att_now is not None
                        and _att_now > _att_base):
                    # v105: раньше флаг здесь НЕ выставлялся — только в
                    # insert_input_paste_like. Из-за этого контрольная сверка
                    # перед отправкой (ниже) видела «поле не совпало с
                    # промптом» — а совпасть оно и не могло, текст уехал в
                    # файл — и пыталась вставить промпт ЗАНОВО, рискуя
                    # создать ВТОРОЕ вложение.
                    self._insert_became_attachment = True
                    self._log("вставка преобразована сайтом во вложение (.txt) — "
                              "отправляю как вложение, без повторных вставок (v104.4)")
                    inserted = True
                    break
                if (_val or "").strip():
                    _mismatch_val = _val
                    self._log("проверка вставки: текст в поле НЕ совпал с отправляемым "
                              "(в поле %d симв., должно быть %d) — вставляю заново (v88.4)."
                              % (len(_val), len(prompt)))
            except (JavascriptException, StaleElementReferenceException):
                el = self.find_input(driver)
            time.sleep(0.3)
        if not inserted and (_mismatch_val or "").strip():
            if self._field_text_too_short(_mismatch_val, prompt):
                # v104.8: в поле явно НЕ наш текст (обрезок недоехавшей вставки
                # или чужое сообщение — например, зеркалированный ввод панели) —
                # отправлять его нельзя (репорт 24.07: qwen отправил голое
                # задание, а доехавшая позже вставка ушла вторым сообщением).
                # Последний шанс: финальная программная вставка + ожидание.
                self._log("в поле лишь %d симв. вместо %d — похоже, вставка не доехала; "
                          "финальная программная вставка (v104.8)."
                          % (len(_mismatch_val or u""), len(prompt or u"")))
                try:
                    self.insert_input(driver, el, prompt)
                    if self._wait_field_matches(driver, el, prompt, 8.0):
                        inserted = True
                except Exception as _e_fin:
                    self._log("финальная вставка не удалась: %s" % _e_fin)
                if not inserted:
                    _val_fin = self._read_input_text(driver, el)
                    self._log("текст после финальной вставки не совпал с prompt — "
                              "отправку блокирую (%d симв. вместо %d)."
                              % (len(_val_fin or u""), len(prompt or u"")))
            else:
                # Сопоставимая длина не доказывает равенство: это может быть
                # старый prompt или его обрезок. Единственное допустимое
                # несовпадение — подтверждённое attachment выше.
                self._log("текст в поле так и не совпал с отправляемым после всех попыток — "
                          "отправку блокирую.")
        if not inserted:
            raise Exception("Не удалось вставить текст в поле ввода (%s)." % self.LOG_TAG)
        # v105: сайт превратил вставку во вложение (kimi: >4000 байт уезжает в
        # .txt) — сообщение уходит БЕЗ единого символа в теле, и модель получает
        # файл без указаний, что с ним делать. Дописываем короткую подпись: она
        # многократно короче порога вложения, поэтому остаётся inline.
        if getattr(self, "_insert_became_attachment", False):
            self._type_attachment_note(driver, el)
        # v104.4: короткая «человеческая» пауза между вставкой и отправкой:
        # человек не жмёт Enter через 15 мс после вставки; заодно сайт успевает
        # обработать большую вставку (репорт 24.07: AI Studio отвечал
        # «permission denied» на мгновенную отправку сразу после вставки мега-промпта).
        time.sleep(0.8 + random.uniform(0.4, 1.4))
        # v104.8: контрольная сверка ПЕРЕД самой отправкой: медленная вставка
        # могла «доехать» и подменить содержимое поля уже ПОСЛЕ проверки
        # (репорт 24.07: qwen), либо текст изменило живое зеркало ввода.
        if not getattr(self, "_insert_became_attachment", False):
            _val_pre = self._read_input_text(driver, el)
            if not self._insert_text_matches(_val_pre, prompt):
                self._log("поле изменилось после проверки (поздняя вставка?) — "
                          "восстанавливаю текст перед отправкой (v104.8).")
                try:
                    # SPA may replace the composer after an Arena vote.
                    # Never reuse its stale Selenium element for recovery.
                    el = self.find_input(driver) or el
                    self.insert_input(driver, el, prompt)
                    self._wait_field_matches(driver, el, prompt, 6.0)
                except Exception as _e_re:
                    self._log("восстановление текста перед отправкой не удалось: %s" % _e_re)
                _val_pre = self._read_input_text(driver, el)
                if not self._insert_text_matches(_val_pre, prompt):
                    raise Exception("Поле ввода подменилось перед отправкой, восстановить "
                                    "текст не удалось (%s)." % self.LOG_TAG)
        self.before_submit(driver, el)
        if not getattr(self, "_insert_became_attachment", False):
            el = self.find_input(driver) or el
            if not self._insert_text_matches(self._read_input_text(driver, el), prompt):
                raise Exception("Поле ввода изменилось перед submit (%s)." % self.LOG_TAG)
        # v51: снимок ПОСЛЕДНЕГО ответа модели ДО отправки — для анти-дубля
        # (защита от возврата СТАРОГО сообщения вместо нового ответа).
        _pre = self.extract_answer_snapshot(driver) or {}  # v88.3: быстрый снимок, без ожидания докачки
        _pre_sig = ((_pre.get("text") or "") + "\x00" + (_pre.get("actionRaw") or ""))
        initial_count = self.count_answers(driver)
        try:
            if cancel_cb is not None and cancel_cb():
                raise ParserCancelled("остановлено пользователем")
            self.submit(driver, el)
        except StaleElementReferenceException:
            el = self.find_input(driver)
            if not el:
                raise Exception("Поле ввода исчезло перед повтором submit (%s)."
                                % self.LOG_TAG)
            if (not getattr(self, "_insert_became_attachment", False)
                    and not self._insert_text_matches(
                        self._read_input_text(driver, el), prompt)):
                raise Exception("Поле ввода подменилось перед повтором submit (%s)."
                                % self.LOG_TAG)
            if cancel_cb is not None and cancel_cb():
                raise ParserCancelled("остановлено пользователем")
            self.submit(driver, el)
        self.after_submit(driver, el)
        sent = self.confirm_sent(driver, el)
        # Сообщение могло не уйти из-за временного глюка сайта (особенно на больших сообщениях/вложениях) —
        # прежде чем сдаваться и терять введённый текст, пробуем повторить отправку (не вставляя текст заново —
        # он всё ещё в поле ввода) несколько раз с нарастающей паузой, давая сайту больше времени на обработку большого текста.
        send_retries = max(0, self.SEND_RETRIES)
        for send_attempt in range(send_retries):
            if sent:
                break
            delay = 1.5 * (send_attempt + 1)
            self._log("сообщение не ушло (повтор %d/%d) — жду %sс и пробую отправить ещё раз." % (send_attempt + 1, send_retries, delay))
            time.sleep(delay)
            try:
                el = self.find_input(driver) or el
                self.before_submit(driver, el)
                if cancel_cb is not None and cancel_cb():
                    raise ParserCancelled("остановлено пользователем")
                # Acceptance may arrive during the delay or preparation. Keep
                # the first submit's request baseline instead of overwriting it.
                sent = self.confirm_sent(driver, el)
                if sent:
                    break
                if (not getattr(self, "_insert_became_attachment", False)
                        and not self._insert_text_matches(
                            self._read_input_text(driver, el), prompt)):
                    raise Exception("Поле ввода изменилось перед повторным submit (%s)."
                                    % self.LOG_TAG)
                if cancel_cb is not None and cancel_cb():
                    raise ParserCancelled("остановлено пользователем")
                self.submit(driver, el)
                self.after_submit(driver, el)
            except (JavascriptException, StaleElementReferenceException) as e:
                self._log("повторная отправка сорвалась с ошибкой: %s" % e)
                continue
            sent = self.confirm_sent(driver, el)
        if not sent:
            # Все повторы исчерпаны, сообщение так и не ушло — НЕ ждём ответ впустую, сразу сообщаем.
            self._log("сообщение НЕ отправилось после %d повтор(ов) — прерываю, ответ не жду." % send_retries)
            return {"text": "[Ошибка]: сообщение не отправилось на сайт даже после %d повтор(ов) "
                            "(текст остался в поле ввода; возможная причина — слишком большой текст сообщения). "
                            "Попробуйте ещё раз." % send_retries,
                    "action": None}
        # v87.9: авто-«Сгенерировать заново». Если ответ не дождались (таймаут)
        # или он пришёл ПУСТЫМ (сервер сайта сбоил и оборвал/не начал генерацию),
        # пробуем нажать у последнего ответа кнопку повтора (try_regenerate
        # наследника) и ждём ответ заново — не более REGENERATE_RETRIES раз.
        # initial_count снимается ДО клика: повтор генерации может как заменить
        # сбойный блок (счётчик не меняется — тогда выручит is_generating), так
        # и добавить новый (счётчик вырастет).
        result = None
        _regen_used = 0
        while True:
            try:
                result = self.wait_for_new_answer(driver, initial_count, progress_cb=progress_cb,
                                                  cancel_cb=cancel_cb, baseline=_pre)
            except TimeoutError:
                if _regen_used < self.REGENERATE_RETRIES:
                    _cnt_before_regen = self.count_answers(driver)
                    if cancel_cb is not None and cancel_cb():
                        raise ParserCancelled("остановлено пользователем")
                    if self.try_regenerate(driver):
                        _regen_used += 1
                        initial_count = _cnt_before_regen
                        self._log("ответ не дождались (таймаут) — нажал «Сгенерировать заново» "
                                  "(попытка %d/%d), жду ответ заново." % (_regen_used, self.REGENERATE_RETRIES))
                        continue
                raise
            time.sleep(0.5)
            # ПЛАН Б: основной парсер дал пустоту -> многоуровневое чтение заново.
            empty = (not result) or (
                not ((result.get("text") or "").strip()) and result.get("actionRaw") is None)
            if empty:
                result = self.extract_answer_robust(driver)
                # v51: анти-дубль для «Плана Б» — грубое извлечение могло схватить
                # СТАРЫЙ ответ (тот, что был на странице ещё до отправки). Дубль не
                # возвращаем: лучше явная ошибка, чем повторно выполненный старый план.
                _sig_b = (((result or {}).get("text") or "") + "\x00" + ((result or {}).get("actionRaw") or ""))
                if (_sig_b.replace("\x00", "").strip()
                        and (_sig_b == _pre_sig or _sig_b in getattr(self, "_returned_sigs", ()))
                        and self.count_answers(driver) <= initial_count):
                    self._log("анти-дубль (План Б): извлечён тот же ответ, что был до отправки — дубль не возвращаю.")
                    return {"text": "[Ошибка]: модель не дала НОВЫЙ ответ (на странице найден только старый). "
                                    "Отправьте сообщение ещё раз.",
                            "action": None}
            _still_empty = (not result) or (
                not ((result.get("text") or "").strip()) and result.get("actionRaw") is None)
            if _still_empty and _regen_used < self.REGENERATE_RETRIES:
                _cnt_before_regen = self.count_answers(driver)
                if cancel_cb is not None and cancel_cb():
                    raise ParserCancelled("остановлено пользователем")
                if self.try_regenerate(driver):
                    _regen_used += 1
                    initial_count = _cnt_before_regen
                    self._log("ответ пришёл ПУСТЫМ — нажал «Сгенерировать заново» "
                              "(попытка %d/%d), жду ответ заново." % (_regen_used, self.REGENERATE_RETRIES))
                    continue
            break
        # v86.2: чистим невидимый мусор из веб-DOM (кейс qwen: NBSP U+00A0, NUL,
        # zero-width) — иначе он попадает в .gd/.tscn и Godot падает на парсинге.
        text = sanitize_llm_text((result or {}).get("text") or "")
        raw_action = sanitize_llm_text((result or {}).get("actionRaw"))
        # v86.8: служебный маркер конца ответа не должен увидеть пользователь в чате.
        text = _strip_done_marker(text)
        error = (result or {}).get("error")
        if error:
            self._log("JS extraction error: %s" % error)
        action = None
        if raw_action is not None:
            action, parse_error = parse_action_json(raw_action)
            if action is None:
                self._log("Не удалось распарсить agent_action: %s" % parse_error)
                self._log("RAW (%d симв.): %s" % (len(raw_action), raw_action[:2000]))
                action = {"action": "parse_error", "raw": raw_action, "error": parse_error}
        # ПЛАН В: основной парсер нигде не нашёл actionRaw (например,
        # сайт отрисовал блок agent_action одиной обратной котировкой вместо
        # ```-блока, и она попала в абзац без особой обработки) — ответ
        # виден в чате, но действие теряется. Страхуемся ещё одним способом:
        # сканируем сырой текст ответа (answer_stream) на встроенный JSON с ключом
        # "action", независимо от того, в какой тег его обёрнул сайт.
        if action is None and raw_action is None:
            try:
                raw_stream = self.answer_stream(driver) or ""
            except Exception:
                raw_stream = ""
            if '"action"' in raw_stream:
                for cand in _find_action_json_candidates(raw_stream):
                    salv_action, _ = parse_action_json(cand)
                    if salv_action is not None:
                        self._log("страховка (план В): JSON-действие найдено в тексте "
                                  "ответа вне ожидаемых тегов — забираю его.")
                        action = salv_action
                        break
        # v53: запоминаем возвращённый ответ (последние 8) — при следующем ожидании
        # анти-дубль отбрасывает такие ответы, если счётчик реплик модели не вырос
        # (защита от «ответа на старый запрос» после перестройки DOM сайтом).
        _sig_ret = (text or "") + "\x00" + (raw_action or "")
        if _sig_ret.replace("\x00", "").strip():
            _mem = getattr(self, "_returned_sigs", None)
            if _mem is None:
                _mem = []
                self._returned_sigs = _mem
            if _sig_ret in _mem:
                _mem.remove(_sig_ret)
            _mem.append(_sig_ret)
            del _mem[:-8]
        return {"text": text, "action": action}
