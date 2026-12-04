import time
import json
import re
import threading
from python.substrate.llm.parsers.action_spellings import JS_LABELS
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import (
    JavascriptException,
    StaleElementReferenceException,
    WebDriverException,
)

from parser_base import (
    BaseSiteParser,
    _safe_execute,
    _escape_bbcode_py,
    _strip_code_fences,
    _extract_json_object,
    _escape_raw_newlines_in_strings,
    _remove_trailing_commas,
    parse_action_json,
    _looks_json_balanced,
    extract_answer_settled,
)

# v88.0: сетевой захват ответа (как у kimi) - общая база net_monitor +
# формат чанков AI Studio в ai_studio_net. Это ДОПОЛНЕНИЕ к DOM-парсеру:
# при недоступном CDP всё работает по-старому, только по DOM.
from cdp_ws import CDPSession, list_targets
from ai_studio_net import AiStudioChatMonitor
from kimi_parser import split_text_and_action

# ---------------------------------------------------------------------------
# JS: извлечение последнего ответа модели.
# Всё завёрнуто в try/catch — скрипт НИКОГДА не должен кидать исключение
# наружу в Python, даже если разметка AI Studio внезапно поменялась.
# JSON action НЕ парсится в JS — сырой текст блока agent_action отдаётся
# в Python, где его гораздо проще "починить".
#
# ВАЖНО (фикс): блок размышлений модели ("Thoughts"/thinking) ИСКЛЮЧАЕТСЯ
# и из текста, и из поиска agent_action, и из замера длины.
# ---------------------------------------------------------------------------

# Общая JS-функция: является ли узел частью «размышлений».
# Если в будущем AI Studio поменяет разметку — добавь селектор сюда.
_JS_IS_THOUGHT = r"""
    function isThoughtNode(node) {
        try {
            var el = (node && node.nodeType === Node.ELEMENT_NODE) ? node
                     : (node ? node.parentElement : null);
            while (el && el !== document.body) {
                var tag = (el.tagName || '').toLowerCase();
                if (tag === 'ms-thought-chunk') return true;
                var cls = (el.className && el.className.toString) ? el.className.toString() : '';
                if (/thought|thinking/i.test(cls)) return true;
                if (el.getAttribute && (el.getAttribute('data-thought') ||
                    el.getAttribute('data-test-thought'))) return true;
                el = el.parentElement;
            }
        } catch (e) {}
        return false;
    }
"""

_THOUGHT_SELECTORS = (
    "ms-thought-chunk, [data-thought], [data-test-thought], "
    ".thought, .thoughts, .model-thoughts"
)

# Мысли + служебный «хром» реплики: шапка (автор Model + время 4:50 PM),
# кнопки и иконки. Без этого замер длины ответа считал шапку за текст
# (ожидание завершалось во время «размышлений» модели), а грубый
# фолбэк отдавал в чат пустое сообщение вида «Model 4:50 PM».
_CHROME_SELECTORS = (
    _THOUGHT_SELECTORS + ", "
    "mat-icon, button, time, "
    '[class*="turn-header" i], [class*="turn-footer" i], '
    '[class*="author" i], [class*="timestamp" i], [class*="actions" i]'
)

JS_EXTRACT_LAST_ANSWER = r"""try {""" + _JS_IS_THOUGHT + r"""
    function extractLastAnswer() {
        const modelTurns = document.querySelectorAll('[data-turn-role="Model"]');
        if (modelTurns.length === 0) return { text: '', actionRaw: null, error: null };
        const lastModelTurn = modelTurns[modelTurns.length - 1];
        const chunks = lastModelTurn.querySelectorAll('div[mssnapshotlink]');
        function escapeBBCode(text) {
            return text.replace(/[\[\]]/g, function(ch) {
                return ch === '[' ? '[lb]' : '[rb]';
            });
        }
        let capturedActionRaw = null; // берём ПОСЛЕДНИЙ найденный agent_action блок
        const actionBlocks = []; let actionLabel = null;
        function walk(node, listDepth) {
            listDepth = listDepth || 0;
            try {
                if (isThoughtNode(node)) return '';
                if (node.nodeType === Node.TEXT_NODE) {
                    return escapeBBCode(node.textContent);
                }
                if (node.nodeType !== Node.ELEMENT_NODE) return '';
                const tag = node.tagName.toLowerCase();
                if (tag === 'ms-code-block') {
                    const lang = (node.getAttribute('data-test-language') || '').trim().toLowerCase();
                    const codeEl = node.querySelector('pre code') || node.querySelector('code');
                    const rawCode = codeEl ? (codeEl.textContent || codeEl.innerText || '') : '';
                    if (__ACTION_LABELS__.includes(lang) && !node.closest('blockquote,q,li,table')) {
                        actionLabel = lang;
                        capturedActionRaw = rawCode; // последний найденный перезапишет предыдущий
                        actionBlocks.push(rawCode);
                        return '\n[color=#888888]— агент предлагает действие (см. ниже) —[/color]\n';
                    }
                    const code = escapeBBCode(rawCode);
                    const header = '[bgcolor=#1f2430][color=#8ab4f8] ▸ ' + (lang ? escapeBBCode(lang) : 'код') + ' [/color][/bgcolor]\n';
                    return '\n' + header + '[bgcolor=#2b2b2b][code]' + code + '[/code][/bgcolor]\n';
                }
                if (['button', 'svg', 'mat-icon'].includes(tag)) return '';
                function collectChildren(node, allowedTags) {
                    let items = [];
                    function scan(n) {
                        for (const child of n.children) {
                            const t = child.tagName.toLowerCase();
                            if (allowedTags.includes(t)) {
                                items.push(child);
                            } else if (t === 'ms-cmark-node') {
                                scan(child);
                            }
                        }
                    }
                    scan(node);
                    return items;
                }
                if (tag === 'ol' || tag === 'ul') {
                    let out = '';
                    let idx = 1;
                    for (const li of collectChildren(node, ['li'])) {
                        const marker = (tag === 'ol') ? (idx + '. ') : '•  ';
                        out += marker + walk(li, listDepth + 1).trim() + '\n';
                        idx++;
                    }
                    if (listDepth > 0) {
                        out = '[indent]' + out.trim() + '[/indent]\n';
                    }
                    return out;
                }
                if (tag === 'table') {
                    let rows = [];
                    function collectRows(n) {
                        for (const child of n.children) {
                            const t = child.tagName.toLowerCase();
                            if (t === 'tr') {
                                rows.push(child);
                            } else if (['thead', 'tbody', 'tfoot', 'ms-cmark-node'].includes(t)) {
                                collectRows(child);
                            }
                        }
                    }
                    collectRows(node);
                    let out = '\n';
                    for (const tr of rows) {
                        const cells = collectChildren(tr, ['th', 'td']).map(function(c) {
                            return walk(c, listDepth).trim();
                        });
                        out += cells.join('\t') + '\n';
                    }
                    return out + '\n';
                }
                let inner = '';
                for (const child of node.childNodes) {
                    inner += walk(child, listDepth);
                }
                if (tag === 'strong') return '[b]' + inner + '[/b]';
                if (tag === 'em') return '[i]' + inner + '[/i]';
                if (node.classList && node.classList.contains('inline-code')) return '[code]' + inner + '[/code]';
                if (tag === 'li') return inner;
                if (['h1', 'h2', 'h3', 'h4'].includes(tag)) return '[b][font_size=20]' + inner + '[/font_size][/b]\n';
                if (tag === 'p') return inner + '\n';
                if (tag === 'hr') return '\n―――――――――――\n';
                if (tag === 'br') return '\n';
                return inner;
            } catch (innerErr) {
                return '';
            }
        }
        let fullText = '';
        let blockHeight = 0;
        try {
            if (chunks.length === 0) {
                const cmarkRoot = lastModelTurn.querySelector('ms-cmark-node.cmark-node') || lastModelTurn;
                fullText += walk(cmarkRoot) + '\n';
                try { blockHeight += cmarkRoot.getBoundingClientRect().height || 0; } catch (eh) {}
            } else {
                for (const chunk of chunks) {
                    if (isThoughtNode(chunk)) continue;
                    const cmarkRoot = chunk.querySelector('ms-cmark-node.cmark-node') || chunk;
                    fullText += walk(cmarkRoot) + '\n';
                    try { blockHeight += cmarkRoot.getBoundingClientRect().height || 0; } catch (eh) {}
                }
            }
        } catch (e) {
            fullText = lastModelTurn.innerText || '';
        }
        fullText = fullText.replace(/\n{3,}/g, '\n\n').trim();
        // Страховка: сканируем все ms-code-block напрямую, если walk() что-то
        // пропустил из-за внутренних try/catch. Блоки в размышлениях ПРОПУСКАЕМ.
        if (capturedActionRaw === null) {
            const codeBlocks = lastModelTurn.querySelectorAll('ms-code-block');
            for (const block of codeBlocks) {
                if (isThoughtNode(block)) continue;
                const lang = (block.getAttribute('data-test-language') || '').trim().toLowerCase();
                if (lang === 'agent_action' && !block.closest('blockquote,li,td')) {
                    const codeEl = block.querySelector('pre code') || block.querySelector('code');
                    if (codeEl) {
                        capturedActionRaw = codeEl.textContent || codeEl.innerText || '';
                    }
                }
            }
        }
        return { text: fullText, actionRaw: capturedActionRaw, actionLabel, actionBlocks, error: null, blockHeight: blockHeight };
    }
    return extractLastAnswer();
} catch (outerErr) {
    return { text: '', actionRaw: null, error: String(outerErr && outerErr.message || outerErr) };
}""".replace('__ACTION_LABELS__', JS_LABELS)

JS_COUNT_MODEL_TURNS = "return document.querySelectorAll('[data-turn-role=\"Model\"]').length;"

# Список селекторов-кандидатов "идёт генерация". Проверяем ВСЕ по очереди —
# если один селектор в UI студии сломается, остальные подстрахуют.
JS_IS_GENERATING = r"""try {
    if (document.querySelector('ms-run-button .spin')) return true;
    if (document.querySelector('ms-run-button .stoppable')) return true;
    const stopBtn = document.querySelector(
        'button[aria-label*="Stop" i], button[aria-label*="стоп" i], button[aria-label*="Останов" i]'
    );
    if (stopBtn) return true;
    if (document.querySelector('.loading-indicator, .thinking-indicator, [data-test-loading="true"]')) return true;
    return false;
} catch (e) {
    return false;
}"""

JS_GET_LAST_MODEL_TEXT_LENGTH = r"""try {
    const modelTurns = document.querySelectorAll('[data-turn-role="Model"]');
    if (modelTurns.length === 0) return 0;
    const last = modelTurns[modelTurns.length - 1];
    return (last.innerText || '').length;
} catch (e) {
    return -1;
}"""

# Длина ТОЛЬКО ответа (без блока размышлений). Клонируем реплику,
# вырезаем мысли и берём textContent (работает на отсоединённом узле,
# в отличие от innerText).
JS_GET_ANSWER_TEXT_LENGTH = r"""try {
    const turns = document.querySelectorAll('[data-turn-role="Model"]');
    if (turns.length === 0) return 0;
    const clone = turns[turns.length - 1].cloneNode(true);
    clone.querySelectorAll('""" + _CHROME_SELECTORS + r"""').forEach(function(n){ n.remove(); });
    return (clone.textContent || '').length;
} catch (e) {
    return -1;
}"""

# Хвост ОТВЕТА (без блока размышлений) для живой трансляции в панель.
JS_GET_ANSWER_PREVIEW = r"""try {
    const turns = document.querySelectorAll('[data-turn-role="Model"]');
    if (turns.length === 0) return '';
    const clone = turns[turns.length - 1].cloneNode(true);
    clone.querySelectorAll('""" + _CHROME_SELECTORS + r"""').forEach(function(n){ n.remove(); });
    const t = (clone.textContent || '').replace(/\s+/g, ' ').trim();
    return t.slice(-260);
} catch (e) {
    return '';
}"""

# ПЛАН Б: грубое извлечение ответа без форматирования. Клонируем реплику,
# вырезаем мысли, последний agent_action забираем напрямую из код-блоков,
# остальное отдаём как чистый textContent. Используется, когда основной
# структурный парсер вернул пустоту (например, AI Studio сменила разметку).
JS_EXTRACT_RAW_FALLBACK = r"""try {
    const turns = document.querySelectorAll('[data-turn-role="Model"]');
    if (turns.length === 0) return { text: '', actionRaw: null, error: 'no model turns' };
    const clone = turns[turns.length - 1].cloneNode(true);
    clone.querySelectorAll('""" + _CHROME_SELECTORS + r"""').forEach(function(n){ n.remove(); });
    let actionRaw = null, terminalAction = false;
    const blocks = clone.querySelectorAll('ms-code-block');
    for (const block of blocks) {
        const lang = (block.getAttribute('data-test-language') || '').trim().toLowerCase();
        if (__ACTION_LABELS__.includes(lang) && !block.closest('blockquote,q,li,table')) {
            const codeEl = block.querySelector('pre code') || block.querySelector('code');
            if (codeEl) {
                const tail = document.createRange();
                tail.selectNodeContents(clone); tail.setStartAfter(block);
                terminalAction = actionRaw === null && ['', '===DONE==='].includes(tail.toString().trim());
                actionRaw = codeEl.textContent || '';
                block.replaceWith(document.createTextNode('\n```'+lang+'\n'+actionRaw+'\n```\n'));
            }
        }
    }
    const text = (clone.textContent || '').trim();
    return { text: text, actionRaw: actionRaw, terminalAction, error: null };
} catch (e) {
    return { text: '', actionRaw: null, error: String(e && e.message || e) };
}""".replace('__ACTION_LABELS__', JS_LABELS)

# Чем модель занята ПРЯМО СЕЙЧАС (для статуса в стиле Gemini): если ответ
# обрывается внутри последнего код-блока — значит, модель сейчас пишет код.
JS_GET_LIVE_ACTIVITY = r"""try {
    const turns = document.querySelectorAll('[data-turn-role="Model"]');
    if (turns.length === 0) return { code: false, lang: '' };
    const clone = turns[turns.length - 1].cloneNode(true);
    clone.querySelectorAll('""" + _CHROME_SELECTORS + r"""').forEach(function(n){ n.remove(); });
    const blocks = clone.querySelectorAll('ms-code-block');
    if (blocks.length === 0) return { code: false, lang: '' };
    const last = blocks[blocks.length - 1];
    const lang = (last.getAttribute('data-test-language') || '').trim().toLowerCase();
    const total = (clone.textContent || '').replace(/\s+/g, ' ').trim();
    const tail = (last.textContent || '').replace(/\s+/g, ' ').trim().slice(-30);
    const writing = tail.length > 0 && total.endsWith(tail);
    return { code: writing, lang: lang };
} catch (e) {
    return { code: false, lang: '' };
}"""


def get_model_turn_count(driver):
    return _safe_execute(driver, JS_COUNT_MODEL_TURNS, default=0) or 0


def is_generating(driver):
    return bool(_safe_execute(driver, JS_IS_GENERATING, default=False))


def get_last_model_text_length(driver):
    val = _safe_execute(driver, JS_GET_LAST_MODEL_TEXT_LENGTH, default=-1)
    return val if val is not None else -1


def get_answer_text_length(driver):
    val = _safe_execute(driver, JS_GET_ANSWER_TEXT_LENGTH, default=-1)
    return val if val is not None else -1


def get_answer_preview(driver):
    val = _safe_execute(driver, JS_GET_ANSWER_PREVIEW, default="")
    return val if isinstance(val, str) else ""


def get_live_activity(driver):
    val = _safe_execute(driver, JS_GET_LIVE_ACTIVITY, default=None)
    return val if isinstance(val, dict) else {"code": False, "lang": ""}


# Полный текст ответа (без «мыслей») с переносами строк — для живого стрима
# прямо в чат панели. textContent не даёт переносов, а innerText не работает
# на отсоединённом клоне — поэтому обходим DOM вручную.
JS_GET_ANSWER_STREAM = r"""try {
    const turns = document.querySelectorAll('[data-turn-role="Model"]');
    if (turns.length === 0) return '';
    const clone = turns[turns.length - 1].cloneNode(true);
    clone.querySelectorAll('""" + _CHROME_SELECTORS + r"""').forEach(function(n){ n.remove(); });
    const BLOCK = /^(P|DIV|LI|PRE|UL|OL|H1|H2|H3|H4|H5|TABLE|TR|SECTION|ARTICLE|MS-CODE-BLOCK)$/;
    function walk(node) {
        if (node.nodeType === 3) return node.data;
        if (node.nodeType !== 1) return '';
        if (node.tagName === 'BR') return '\n';
        let s = '';
        for (let i = 0; i < node.childNodes.length; i++) s += walk(node.childNodes[i]);
        if (BLOCK.test(node.tagName)) s += '\n';
        return s;
    }
    let text = walk(clone);
    text = text.replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n');
    if (text.length > 30000) text = text.slice(0, 30000);
    return text.replace(/^\s+/, '');
} catch (e) {
    return '';
}"""


def get_answer_stream(driver):
    val = _safe_execute(driver, JS_GET_ANSWER_STREAM, default="")
    return val if isinstance(val, str) else ""


def _extract_last_answer_once(driver):
    return _safe_execute(
        driver, JS_EXTRACT_LAST_ANSWER,
        default={"text": "", "actionRaw": None, "error": "execute_script failed"}
    )


def extract_last_answer(driver):
    # v86.23: двойное чтение + ожидание докачки тел меток/===DONE===
    # v88.1: net_fallback_fn — если DOM обрезал ответ, сеть отдаёт полный
    # текст мгновенно (не ждём 8 циклов × 2.5с).
    def _net_fallback():
        try:
            mon = AiStudioParser._monitor
            if mon is None:
                return u""
            # v105: защита от УСТАРЕВШЕГО текста. Раньше калитка сетевого
            # фолбэка открывалась только когда в DOM УЖЕ был текст (не хватало
            # лишь тел меток) — там монитор почти наверняка держал текущий
            # ответ. Теперь она открывается и при ПУСТОМ DOM (обрезание по
            # высоте блока), а это ровно окно «наш POST ушёл, ответ ещё не
            # пришёл», где current_text() — ещё ПРОШЛЫЙ ответ. Без сверки
            # счётчика фолбэк отдал бы его как новый (дубль в панели).
            #
            # Сверяемся с answer_request_count (номер POST, чей ответ РЕАЛЬНО
            # лежит в буфере), а не chat_request_count, который растёт уже на
            # requestWillBeSent — урок v88.10, выученный на qwen.
            try:
                if not mon._cdp.is_alive():
                    return u""
            except Exception:
                return u""
            before = AiStudioParser._req_count_before_send
            if before is not None and mon.answer_request_count() <= before:
                return u""
            return mon.current_text() or u""
        except Exception:
            return u""
    return extract_answer_settled(
        driver, _extract_last_answer_once, is_generating_fn=is_generating,
        log_tag=u"[ai_parser]", net_fallback_fn=_net_fallback,
        allow_external_ref_tail=False)


# Шапка реплики в textContent: "Model 4:50 PM" / "User 12:03" в начале строки.
_TURN_HEADER_RE = re.compile(r"^\s*(?:Model|User)\s+\d{1,2}:\d{2}(?:\s*[APap]\.?[Mm]\.?)?\s*")


def _strip_turn_chrome(text: str) -> str:
    """Убирает шапку реплики (автор + время) из грубого textContent-фолбэка.
    Если после чистки ничего не осталось — ответ считается пустым и парсер
    продолжает ждать/перечитывать, а не шлёт в чат пустое сообщение."""
    cleaned = text or ""
    prev = None
    while prev != cleaned:
        prev = cleaned
        cleaned = _TURN_HEADER_RE.sub("", cleaned, count=1)
    return cleaned.strip()


# ---------------------------------------------------------------------------
# Парсер AI Studio на базе общего менеджера парсинга (parser_base).
# Вся общая логика (ожидание ответа, план Б, разбор agent_action) — в
# BaseSiteParser; здесь только «где что лежит» на странице AI Studio.
# ---------------------------------------------------------------------------

_JS_FIND_INPUT = """
function findInput(root) {
    let nodes = [root];
    while (nodes.length > 0) {
        let node = nodes.shift();
        if (node.tagName === 'TEXTAREA') return node;
        if (node.shadowRoot) nodes.push(node.shadowRoot);
        for (let child of node.children) nodes.push(child);
    }
    return null;
}
return findInput(document.body);
"""

_JS_INSERT = """
let el = arguments[0];
el.focus();
el.value = arguments[1];
el.dispatchEvent(new Event('input', { bubbles: true }));
el.dispatchEvent(new Event('change', { bubbles: true }));
"""


_JS_USER_TURN_COUNT = "return document.querySelectorAll('[data-turn-role=\"User\"]').length;"


class _DeliveryUncertainError(RuntimeError):
    pass


class AiStudioParser(BaseSiteParser):
    """Google AI Studio: сайт-специфичная часть поверх BaseSiteParser."""

    LOG_TAG = "ai_parser"
    # v104.5: на AI Studio эмулированный Ctrl+V ломает первую генерацию
    # («permission denied» / «An internal error has occurred», репорт 24.07);
    # старая программная вставка работала без ошибок — возвращаем её.
    PASTE_PLAN_A = False
    WINDOW_URL_MATCH = "aistudio.google.com"
    START_PHASE = "жду начала ответа"
    QUIET_PERIOD = 2.5
    POLL_INTERVAL = 0.25

    # v88.0: сетевой монитор GenerateContent (общий на процесс, как у kimi)
    _monitor = None
    _monitor_lock = threading.Lock()
    _monitor_next_retry = 0.0
    _req_count_before_send = None
    _monitor_window = None

    def _ensure_monitor(self, driver):
        """Возвращает живой AiStudioChatMonitor или None (чистый DOM-режим).
        Неудачные попытки подключения кэшируются на 30 секунд, чтобы не
        дёргать DevTools-порт на каждый опрос цикла ожидания."""
        with AiStudioParser._monitor_lock:
            mon = AiStudioParser._monitor
            try:
                window = driver.current_window_handle
            except Exception:
                return None
            if window != AiStudioParser._monitor_window:
                if mon is not None:
                    mon._cdp.close()
                AiStudioParser._monitor = None
                AiStudioParser._monitor_window = window
                AiStudioParser._monitor_next_retry = 0.0
                AiStudioParser._req_count_before_send = None
                mon = None
            try:
                if mon is not None and mon._cdp.is_alive():
                    return mon
            except Exception:
                pass
            now = time.time()
            if now < AiStudioParser._monitor_next_retry:
                return None
            cdp = None
            try:
                # Bind to Selenium's current page, never the first same-site tab.
                target_id = driver.execute_cdp_cmd("Target.getTargetInfo", {})["targetInfo"]["targetId"]
                ws_url = next(t["webSocketDebuggerUrl"] for t in list_targets()
                              if t.get("type") == "page" and t.get("id") == target_id)
                cdp = CDPSession(ws_url)
                # подписки регистрируются в конструкторе ДО Network.enable,
                # чтобы не потерять первые события (как у kimi, v87.1)
                new_mon = AiStudioChatMonitor(cdp)
                if mon is not None:
                    # переподключение: счётчики не обнуляются
                    new_mon._assistant_message_count = mon.assistant_message_count()
                    new_mon._chat_request_count = mon.chat_request_count()
                cdp.send_command("Network.enable")
                if mon is not None:
                    mon._cdp.close()
                AiStudioParser._monitor = new_mon
                print("[ai_parser] сетевой монитор GenerateContent подключён")
                return new_mon
            except Exception as e:
                if cdp is not None:
                    cdp.close()
                AiStudioParser._monitor_next_retry = now + 30.0
                print("[ai_parser] сетевой монитор недоступен (%s) - работаю только по DOM" % e)
                return None

    def count_answers(self, driver):
        return get_model_turn_count(driver)

    def answer_len(self, driver):
        dom_len = get_answer_text_length(driver)
        # v88.0: пока идёт сетевой запрос, текст из сети опережает DOM -
        # прогресс виден даже когда DOM ещё «молчит» (класс проблем
        # «долго думала - ПУСТОЙ ответ», см. kimi v87.8). После завершения
        # запроса источник длины снова DOM, чтобы устаревший сетевой текст
        # прошлого обмена не ломал quiet-период.
        mon = self._ensure_monitor(driver)
        if mon is not None and mon.is_generating():
            try:
                net_len = len(mon.current_text())
            except Exception:
                net_len = 0
            if net_len > max(dom_len, 0):
                return net_len
        return dom_len

    def answer_preview(self, driver):
        return get_answer_preview(driver)

    def answer_stream(self, driver):
        text = get_answer_stream(driver)
        if text:
            return text
        # v88.0: DOM ещё пуст, но сеть уже стримит ответ - показываем его
        mon = self._ensure_monitor(driver)
        if mon is not None and mon.is_generating():
            return mon.current_text()
        return ""

    def is_generating(self, driver):
        # v88.0: сетевой признак (активный запрос GenerateContent) надёжнее
        # DOM-спиннера; DOM остаётся запасным признаком
        mon = self._ensure_monitor(driver)
        if mon is not None and mon.is_generating():
            return True
        return is_generating(driver)

    def net_answer_ready(self, driver):
        """v105: сеть подтверждает готовый ответ на НАШ запрос.

        Сторожевой таймер принимает такой ответ СРАЗУ (быстрый путь v88.12).
        Раньше метод был только у qwen, а AI Studio наследовал базовый
        return False — и в свёрнутом окне, где DOM пуст и answer_len()==0,
        ожидание выезжало на МЕДЛЕННОМ пути: «один и тот же ответ должен быть
        увиден дважды» (в логе — «готовый ответ найден на странице»). Отсюда
        и было «читает, но заметно дольше, чем в развёрнутом».
        """
        mon = AiStudioParser._monitor
        if mon is None:
            return False
        try:
            if not mon._cdp.is_alive():
                return False
            before = AiStudioParser._req_count_before_send
            # answer_request_count — номер POST, чей ответ РЕАЛЬНО лежит в
            # буфере; chat_request_count растёт уже на requestWillBeSent, и
            # сверка с ним пускала бы ПРОШЛЫЙ ответ (урок v88.10 у qwen).
            if before is not None and mon.answer_request_count() <= before:
                return False
            return bool(mon.is_finished())
        except Exception:
            return False

    def get_live_activity(self, driver):
        return get_live_activity(driver)

    def extract_answer(self, driver):
        return extract_last_answer(driver)

    def extract_answer_snapshot(self, driver):
        # v88.3: мгновенный снимок для анти-дубля перед отправкой — БЕЗ
        # «устаканивания» (extract_last_answer ждала докачку тел меток до
        # 8×2.5 с и задерживала отправку уже вставленного текста).
        return _extract_last_answer_once(driver)

    def extract_raw_fallback(self, driver):
        raw = _safe_execute(driver, JS_EXTRACT_RAW_FALLBACK, default=None) or {}
        result = {
            "text": _strip_turn_chrome(raw.get("text") or ""),
            "actionRaw": raw.get("actionRaw"), "source": _strip_turn_chrome(raw.get("text") or ""),
            "domTerminal": raw.get("terminalAction") is True,
        }
        if result["text"] or result["actionRaw"]:
            return result
        # v88.0: план В - DOM пуст, но сеть захватила ответ (страховка от
        # смены разметки AI Studio). Сетевой текст берётся только если
        # буфер принадлежит НОВОМУ ответу, а не только уже ушёл новый POST.
        mon = AiStudioParser._monitor
        before = AiStudioParser._req_count_before_send
        try:
            if (mon is not None and before is not None and mon._cdp.is_alive()
                    and mon.answer_request_count() > before):
                net = (mon.current_text() or "").strip()
                if net:
                    text, action_raw = split_text_and_action(net)
                    print("[ai_parser] план В: ответ взят из сетевого захвата (%d симв.)" % len(net))
                    return {"text": text, "actionRaw": action_raw, "source": net}
        except Exception:
            pass
        return result

    def find_input(self, driver):
        return driver.execute_script(_JS_FIND_INPUT)

    def insert_input(self, driver, el, prompt):
        driver.execute_script("arguments[0].value = '';", el)
        time.sleep(0.2)
        driver.execute_script(_JS_INSERT, el, prompt)

    def before_submit(self, driver, el):
        # «Толчок» Angular: пробел + backspace, чтобы поле точно заметило текст.
        time.sleep(1)
        try:
            el.send_keys(Keys.SPACE)
            el.send_keys(Keys.BACKSPACE)
        except StaleElementReferenceException:
            pass
        time.sleep(0.5)

    def submit(self, driver, el):
        # v88.0: снимок счётчика POST до отправки - страховка от устаревшего
        # сетевого текста в extract_raw_fallback (как _req_count_before_send у kimi)
        mon = self._ensure_monitor(driver)
        AiStudioParser._req_count_before_send = (
            mon.chat_request_count() if mon is not None else None)
        self._submit_monitor = mon
        self._submit_window = driver.current_window_handle
        try:
            self._user_turns_before_send = driver.execute_script(_JS_USER_TURN_COUNT)
        except WebDriverException:
            self._user_turns_before_send = None
        el.send_keys(Keys.CONTROL, Keys.ENTER)

    def confirm_sent(self, driver, el):
        # A dispatched shortcut is not proof that the page accepted the prompt.
        deadline = time.monotonic() + 5.0
        while True:
            try:
                if driver.current_window_handle != self._submit_window:
                    break
                mon = self._submit_monitor
                before = AiStudioParser._req_count_before_send
                if mon is not None and before is not None and mon.chat_request_count() > before:
                    return True
                if (self._user_turns_before_send is not None
                        and driver.execute_script(_JS_USER_TURN_COUNT) > self._user_turns_before_send):
                    return True
            except WebDriverException:
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(0.2, remaining))
        raise _DeliveryUncertainError(
            "Не удалось подтвердить отправку сообщения в AI Studio. "
            "Оно могло быть принято; автоматический повтор отключён во избежание дубля. "
            "Проверьте чат перед ручным повтором.")

    def send_message_and_get_response(self, driver, prompt, input_retries=None,
                                      progress_cb=None, cancel_cb=None, prefer_url=None):
        try:
            return super().send_message_and_get_response(
                driver, prompt, input_retries=input_retries, progress_cb=progress_cb,
                cancel_cb=cancel_cb, prefer_url=prefer_url)
        except _DeliveryUncertainError as exc:
            self._log(str(exc))
            return {"text": "[Ошибка]: " + str(exc), "action": None}


PARSER = AiStudioParser()


# --- Обёртки для совместимости со старым интерфейсом модуля ---

def extract_last_answer_robust(driver, retries=3, delay=1.5):
    return PARSER.extract_answer_robust(driver, retries=retries, delay=delay)


def wait_for_new_answer(driver, initial_model_count, timeout=900,
                        quiet_period=2.5, hard_quiet_period=45.0, poll_interval=0.25,
                        post_quiet_grace=6.0, progress_cb=None):
    return PARSER.wait_for_new_answer(
        driver, initial_model_count, timeout=timeout, quiet_period=quiet_period,
        hard_quiet_period=hard_quiet_period, poll_interval=poll_interval,
        post_quiet_grace=post_quiet_grace, progress_cb=progress_cb)


def send_message_and_get_response(driver, prompt, input_retries=3, progress_cb=None, cancel_cb=None, prefer_url=None):
    return PARSER.send_message_and_get_response(
        driver, prompt, input_retries=input_retries, progress_cb=progress_cb,
        cancel_cb=cancel_cb, prefer_url=prefer_url)
