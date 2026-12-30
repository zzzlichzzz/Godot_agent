"""Transport failures of the current Qwen completion, on the exact composer tab."""
import re
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from .cdp_ws import CDPSession, find_page_ws_url_for_target


def completion(url):
    page = urlsplit(url)
    return (page.scheme == 'https' and page.netloc in ('chat.qwen.ai','chat.qwen.ai:443')
            and page.path.rstrip('/') == '/api/v2/chat/completions')


class QwenRequestWatch:
    def __init__(self, cdp):
        self.cdp = cdp
        self.lock = Lock()
        self.current = self.failure = self.chat_id = None
        cdp.on_event('Network.requestWillBeSent', self.request)
        cdp.on_event('Network.responseReceived', self.response)
        cdp.on_event('Network.loadingFailed', self.failed)

    def request(self, event):
        req = event.get('request', {})
        url = req.get('url', '')
        if req.get('method') == 'POST' and completion(url):
            ids = parse_qs(urlsplit(url).query, keep_blank_values=True).get('chat_id', [])
            with self.lock:
                if self.current is not None or len(ids) > 1:
                    self.failure = 'неоднозначный запрос'
                else:
                    self.current = event['requestId']
                    if ids: self.chat_id = ids[0]

    def response(self, event):
        response = event['response']
        status = response['status']
        if status != 200:
            self.mark(event, 'HTTP %d' % status)
        elif not completion(response['url']) or response.get('mimeType','').split(';')[0].strip().lower() != 'text/event-stream':
            self.mark(event, 'неожиданный поток ответа')

    def failed(self, event):
        code = event.get('errorText', '')
        self.mark(event, code if re.fullmatch(r'net::ERR_[A-Z0-9_]{1,60}', code) else 'network error')

    def mark(self, event, failure):
        with self.lock:
            if self.current and event['requestId'] == self.current:
                self.failure = failure

    @classmethod
    def attach(cls, driver):
        if urlsplit(driver.current_url).hostname != 'chat.qwen.ai': return None
        cdp = None
        try:
            addr = driver.capabilities['goog:chromeOptions']['debuggerAddress']
            host, port = addr.rsplit(':', 1)
            if host not in ('localhost', '127.0.0.1'): return None
            url = find_page_ws_url_for_target(driver.current_window_handle, host, int(port), timeout=1)
            if not url: return None
            cdp = CDPSession(url); watch = cls(cdp)
            cdp.send_command('Network.enable', timeout=2)
            return watch
        except Exception:
            if cdp: cdp.close()
            return None  # DOM notices remain available without a monitor.
