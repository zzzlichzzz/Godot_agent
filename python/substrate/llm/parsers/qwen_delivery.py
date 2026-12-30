"""One Qwen dispatch. Provider notices are UI state, never model answers."""
import time

from selenium.common.exceptions import StaleElementReferenceException, WebDriverException
from selenium.webdriver.common.keys import Keys
from urllib3.exceptions import HTTPError

from parser_base import ParserCancelled
from python.kernel.errors import AppError
from . import qwen_parser as native
from .qwen_parser import QwenParser
from .qwen_choices import QwenChoices
from .qwen_composer import QwenPage, composer
from .panel_frame import PanelFrame
from .qwen_rename import rename_block
from ..browser.qwen_request_watch import QwenRequestWatch
from ..browser.qwen_turn import TurnMonitor


# Only the current assistant shell and provider notifications are eligible. Text in
# the composer, quoted code, reasoning and Markdown is conversation content.
_NOTICES = r'''
const turns = document.querySelectorAll('.qwen-chat-message-assistant');
const last = turns[turns.length-1];
const skip = '[class*="markdown"],pre,code,blockquote,[contenteditable],textarea,'+
    '[class*="message-user"],[class*="user-message"],[class*="thinking"],[aria-hidden="true"]';
const selector = '[role="alert"],[role="status"],[class*="error" i],[class*="toast" i],[class*="notification" i]';
const candidates = [...document.querySelectorAll(selector)];
if(last) candidates.push(last);
const notices = []; let terminal = false;
for(const el of candidates){
    const owner = el.closest('.qwen-chat-message-assistant');
    if(owner && owner !== last || el.closest(skip) || !el.checkVisibility({visibilityProperty:true})) continue;
    // Do not read the whole surrounding turn as if quoted prose were a notice.
    if(el.querySelector(skip)) continue;
    const t = el.innerText.replace(/\s+/g,' ').trim();
    const error = /^(?:Oops! There was an issue connecting to Qwen[\w. -]{0,48}\.?(?: |$))?(Invalid input chat parent_id [\w-]{1,80} is not exist)\.?($| (?:Retry|Regenerate|Try again)\b)/i.exec(t)
        || /^(Oops! There was an issue connecting to Qwen[\w.-]{0,48})\.?$/i.exec(t)
        || /^(Network (?:error|connection (?:error|failed))|Failed to fetch|Load failed|Ошибка сети|Сетевая ошибка|网络错误)(?:[.!:。]|$| (?:Retry|Please|Try again|Повторить)\b)/i.exec(t);
    if(error){
        notices.push([el,error[1]]);
        if(owner) terminal=true;
    }
}
return [notices,terminal];
'''


class _TurnParser(QwenParser):
    """Read only this send's first response on the watch's exact target."""
    def _ensure_monitor(self):
        if self.watch and self._monitor is None:
            self._monitor = TurnMonitor(self.watch.cdp)
        return self._monitor

    def _completed(self):
        if self._monitor and self.watch.cdp.is_alive() and not self.watch.failure:
            return self._monitor.completed(self.watch.current)
        return ()

    def _net_live_text(self):
        mon = self._monitor
        if (mon and mon._cdp.is_alive() and not self.watch.failure and
                mon.answer_request_count() == mon.chat_request_count() == 1):
            return mon.current_text()
        return None

    def net_answer_ready(self, driver):
        return len(self._completed()) == 1

    def extract_raw_fallback(self, driver):
        if self.net_answer_ready(driver):
            text = self._net_live_text()
            if text:
                prose, raw = native.split_net_text_and_action(text)
                return {'text':prose, 'actionRaw':raw, 'source':text}
        return None


def _uncertain(message):
    return AppError('unavailable', message+' Проверьте чат Qwen перед повторной отправкой.',
                    details={'retry_prompt': True})


class QwenDelivery(PanelFrame, _TurnParser):
    SEND_RETRIES = REGENERATE_RETRIES = 0

    def __init__(self, project=None, addon=None, valid_read=None, *, driver=None, window=None):
        self.project, self.addon, self.valid_read = project, addon, valid_read
        self.driver, self.window = driver, window
        self.watch = self._monitor = None
        self.page = None
        self.composer_touched = False

    def send_message_and_get_response(self, driver, prompt, *, prefer_url=None, cancel_cb=None, **kwargs):
        self._baseline = None
        self._failed = False
        self._stop = cancel_cb
        self.choices = None
        self.watch = self._monitor = None
        self.composer_touched = False

        def poll():
            self.check_wait(driver)
            return False

        try:
            self.page = QwenPage(self.driver or driver, prefer_url, self.window)
            reply = super().send_message_and_get_response(driver, prompt, prefer_url=prefer_url, cancel_cb=poll, **kwargs)
            self.check_wait(driver)
            branches = self._completed()
            if self.choices and self.choices.frame:
                if len(branches) < 2: raise _uncertain('Поток вариантов Qwen не подтверждён.')
                return {'text':self.choices.frame['text'],'action':self.choices.action}
            if not reply or str(reply.get('text','')).startswith('[Ошибка]') or not (reply.get('text') or reply.get('action')):
                raise _uncertain('Новый ответ не подтверждён.')
            proposal = rename_block(reply.get('text') or '') if isinstance(reply,dict) else None
            frame = self.accepted_frame or {}
            if branches or self.watch and self.watch.current:
                if len(branches) != 1 or (frame.get('source') or '').strip() != branches[0]:
                    raise _uncertain('Поток ответа Qwen не подтверждён.')
            elif (proposal or reply.get('action') or frame.get('actionRaw') or
                  '```' in (frame.get('text') or '') or '~~~' in (frame.get('text') or '')):
                raise _uncertain('Поток действия Qwen не подтверждён.')
            if proposal:
                prose, action, _ = proposal
                if reply.get('action') not in (None, action):
                    return {'text':prose,'action':{'action':'parse_error','error':'Несовпадающие действия Qwen'}}
                return dict(reply,text=prose,action=action)
            return reply
        except ParserCancelled:
            if self.page.dispatched: raise _uncertain('Ожидание остановлено после отправки.') from None
            raise
        except TimeoutError:
            if self.page and self.page.dispatched: raise _uncertain('Истекло время ожидания ответа.') from None
            raise AppError('unavailable','Qwen: истекло время ожидания. Запрос не отправлен.') from None
        except (WebDriverException, HTTPError) as error:
            if self.page and self.page.dispatched: raise _uncertain('Не удалось подтвердить доставку.') from None
            if isinstance(error, StaleElementReferenceException):
                raise AppError('conflict','Qwen: поле ввода изменилось. Запрос не отправлен.') from None
            raise AppError('unavailable','Qwen: вкладка или поле ввода недоступны. Запрос не отправлен.') from None
        except AppError as error:
            if self.page and self.page.dispatched and error.kind == 'conflict':
                raise AppError('conflict',error.message+' Проверьте чат Qwen перед повтором.',
                               details={'retry_prompt':True}) from None
            raise
        finally:
            if self.watch: self.watch.cdp.close()

    def switch_to_site_window(self, driver, prefer_url=None):
        # SavedPage selected this tab. Never search other tabs by host.
        self.page.require(driver)

    def find_input(self, driver):
        self.page.require(driver)
        return composer(driver)

    def _enter_prompt(self, driver, prompt, retries, cancel_cb):
        deadline = time.monotonic() + self.INPUT_WAIT_TIMEOUT
        while True:
            self._check_notice(driver)
            field = self.find_input(driver)
            if field: break
            if time.monotonic() >= deadline:
                raise AppError('unavailable','Qwen: не найдено единственное доступное поле чата. Запрос не отправлен.')
            time.sleep(self.POLL_INTERVAL)
        self.composer_touched = True
        self.insert_input_for_send(driver, field, prompt)
        return field

    def insert_input_for_send(self, driver, el, prompt):
        self.page.edit(driver, el, prompt, write=True)

    def _prepare_submission(self, driver, el, prompt):
        self.before_submit(driver, el)
        self._check_notice(driver)
        self.page.edit(driver, el, prompt, write=False)
        return el

    def check_wait(self, driver):
        self._check_notice(driver)
        if not self.choices or not self.page.dispatched: return
        if self.watch and self.watch.current:
            if not self._monitor or not self.watch.cdp.is_alive():
                raise _uncertain('Поток ответа Qwen не завершён.')
            # The reader can close successfully between snapshots. Only decide
            # that the stream failed from a snapshot taken *after* it closed.
            if not self._monitor.answer_request_count() or self._monitor.is_generating(): return
            if not self._completed():
                raise _uncertain('Поток ответа Qwen не завершён.')
        self.choices.resolve(driver,self._check_notice,verify=self._verify_cards)

    def _verify_cards(self, options):
        branches = self._completed()
        if len(branches) != len(options) or any(not row[1] or row[1].strip() != text
                                               for row, text in zip(options, branches)):
            raise _uncertain('Поток ответа Qwen не совпадает с карточками на странице.')

    def _check_notice(self, driver):
        if self._stop and self._stop():
            raise ParserCancelled('остановлено пользователем')
        self.page.require(driver)
        if self._baseline is not None:
            notices, _ = driver.execute_script(_NOTICES)
            current = {tuple(notice) for notice in notices}
            self._failed |= bool(current - self._baseline)
            self._baseline.intersection_update(current)
            failure = self.watch.failure if self.watch else None
            if self._failed or failure:
                why = ' ('+failure+')' if failure else ''
                raise _uncertain('Ошибка соединения с Qwen'+why+'.')

    def is_generating(self, driver):
        self.check_wait(driver)
        if self.choices and self.choices.frame: return False
        if self.watch and self.watch.current and not self._completed(): return True
        if self._baseline is None and driver.execute_script(_NOTICES)[1]:
            # A failed turn may never get the normal completion footer.
            return False
        return bool(driver.execute_script(native.JS_IS_GENERATING))

    def answer_stream(self, driver):
        # A plain winner must not acquire an unjudged JSON action via Plan B.
        if self.choices and self.choices.frame: return ''
        if self.watch and self.watch.current and not self._completed():
            return (self._net_live_text() or '').replace('===DONE===', '')
        return super().answer_stream(driver)

    def wait_for_new_answer(self, driver, *args, **kwargs):
        self.check_wait(driver)
        if self.choices and self.choices.frame: return self.choices.frame
        result=super().wait_for_new_answer(driver,*args,**kwargs)
        self.check_wait(driver)
        return (self.choices and self.choices.frame) or result

    def extract_answer(self, driver):
        # The native final DOM read can wait 240 seconds without polling Stop.
        # Keep its composed (including code) snapshot and network completeness
        # criteria, but poll the owner and provider notice between reads.
        deadline = time.monotonic() + 240
        previous = None
        post_gen = 0
        while True:
            self.check_wait(driver)
            if self.choices and self.choices.frame: return self.choices.frame
            if self.net_answer_ready(driver):
                text = self._net_live_text() or ''
                prose, raw = native.split_net_text_and_action(text)
                if text and not (raw and native.answer_transfer_incomplete(raw, text)):
                    return {'text': prose, 'actionRaw': raw, 'error': None, 'source':text}
            frame = self.extract_answer_snapshot(driver)
            text, raw = frame['text'], frame['actionRaw']
            incomplete = (raw and native.answer_transfer_incomplete(raw, text)
                          or native.height_says_incomplete(text, native.block_height(driver)))
            if not text or (frame == previous and not incomplete):
                return frame
            if not self.is_generating(driver): post_gen += 1
            if post_gen > 8 or time.monotonic() >= deadline: return frame
            previous = frame
            next_read = time.monotonic() + 2
            while time.monotonic() < next_read:
                self.check_wait(driver)
                time.sleep(self.POLL_INTERVAL)

    def _submit_prompt(self, driver, el, prompt, cancel_cb):
        # The shared submit hook retries stale elements. Even a failed key command
        # can have been delivered, so this provider issues exactly one command.
        if self.page.dispatched: raise _uncertain('Не удалось подтвердить отправку.')
        self.check_wait(driver)
        self._baseline = {tuple(notice) for notice in driver.execute_script(_NOTICES)[0]}
        self.choices = QwenChoices(driver,self.project,self.addon,self.valid_read,getattr(self,'rank',None))
        self.watch = QwenRequestWatch.attach(driver)
        self._ensure_monitor()
        self.page.before_enter(driver, el, prompt, self.watch)
        self._check_notice(driver)
        if self.watch and self.watch.current: self.page._changed()
        self.page.dispatched = True
        el.send_keys(Keys.ENTER)
        self.after_submit(driver, el)

    def after_submit(self, driver, el):
        # Give the composer time to clear without issuing another Enter or Send.
        deadline = time.monotonic()+3
        while time.monotonic() < deadline:
            self.check_wait(driver)
            if self.watch and self.watch.current: return
            if driver.execute_script('return arguments[0].value === "";', el): return
            time.sleep(.2)
        raise _uncertain('Текст остался в поле ввода. Доставка не подтверждена.')
