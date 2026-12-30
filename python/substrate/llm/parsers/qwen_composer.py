"""The selected Qwen tab, its only editable chat field and its first conversation URL."""
from selenium.common.exceptions import WebDriverException

from python.kernel.errors import AppError
from ..browser import sites
from ..browser.page_origin import permanent, route


_FIELD = r'''
function composer() {
    const visible = el => el.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
        !el.closest('[hidden],[inert],[aria-hidden=true]') && el.offsetWidth && el.offsetHeight;
    if ([...document.querySelectorAll('dialog[open],[role=dialog]')].some(visible)) return null;
    const fields = [...document.querySelectorAll('textarea.message-input-textarea,textarea#chat-input')]
        .filter(el => visible(el) && !el.matches(':disabled,[readonly]') &&
            !el.closest('[aria-disabled=true],[aria-readonly=true],dialog,[role=dialog],[role=search]'));
    return fields.length === 1 ? fields[0] : null;
}
'''

_EDIT = _FIELD + r'''
const [field, target, text, write] = arguments;
const valid = () => location.origin + (location.pathname.replace(/\/+$/, '') || '/') === target &&
    field.isConnected && field === composer();
if (!valid()) return false;
field.focus({preventScroll:true});
if (!valid() || document.activeElement !== field) return false;
// Keep the check and the single edit in the same task. No system clipboard,
// keyboard shortcuts or synthetic Enter for a multiline draft.
if (write && field.value !== text) {
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(field,text);
    field.dispatchEvent(new Event('input',{bubbles:true}));
}
return valid() && document.activeElement === field && field.value === text;
'''

_USERS = '''const users = [...document.querySelectorAll('.qwen-chat-message-user')];'''
_SENT = _USERS + r'''
const last=users.at(-1), norm=s=>s.replace(/\s+/g,' ').trim();
if (!last || !last.checkVisibility({visibilityProperty:true}) || last.closest('[aria-hidden=true]')) return null;
return [last,...last.querySelectorAll('p,.message-content,.chat-user-message,.whitespace-pre-wrap')]
    .some(n=>norm(n.innerText||'')===norm(arguments[0])) ? last : null;
'''


def composer(driver):
    return driver.execute_script(_FIELD + 'return composer();')


class QwenPage:
    def __init__(self, driver, url, window=None):
        self.driver = driver
        self.window = window or driver.current_window_handle
        self.site = sites.get_site('qwen')
        self.target = route(self.site, url)
        self.dispatched = False
        self.conflict = False
        self.watch = None

    def _changed(self):
        self.conflict = True
        raise AppError('conflict', 'Qwen: вкладка, адрес или поле ввода изменились. Откройте выбранный чат ещё раз.')

    def require(self, driver):
        if (self.conflict or not self.target or driver is not self.driver or
                driver.current_window_handle != self.window):
            self._changed()
        actual = route(self.site, driver.current_url)
        if actual != self.target:
            # A first transition is allowed only after Enter. Freeze the first
            # verified id even if the same message is still visible on a later URL.
            if not self.dispatched or self.target != self.site['new_chat_url'] or not permanent(self.site, actual):
                self._changed()
            user = driver.execute_script(_SENT, self.prompt)
            if not (user and user not in self.previous) and not self._matches_request(actual):
                self._changed()
            if driver.current_window_handle != self.window or route(self.site, driver.current_url) != actual:
                self._changed()
            self.target = actual
        if self.watch and self.watch.chat_id and permanent(self.site, actual) and not self._matches_request(actual):
            self._changed()
        return actual

    def _matches_request(self, url):
        return self.watch and self.watch.chat_id == url.rsplit('/', 1)[-1]

    def edit(self, driver, field, text, *, write):
        self.require(driver)
        value = text.replace('\r\n', '\n').replace('\r', '\n')
        if driver.execute_script(_EDIT, field, self.target, value, write) is not True:
            self._changed()

    def before_enter(self, driver, field, prompt, watch):
        self.previous = driver.execute_script(_USERS + 'return users;')
        self.prompt = prompt
        self.edit(driver, field, prompt, write=False)
        if watch and watch.current: self._changed()
        self.watch = watch

    def mirror_input(self, driver, text, prefer_url=None):
        try:
            if route(self.site, prefer_url) != self.target: return False
            self.require(driver)
            field = composer(driver)
            if not field: return False
            self.edit(driver, field, text, write=True)
            return True
        except (AppError, WebDriverException):
            return False
