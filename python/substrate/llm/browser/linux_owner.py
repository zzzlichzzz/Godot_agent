"""Linux launch adapter for the dedicated browser. Never attach to a pre-existing listener."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.request

from selenium import webdriver
from selenium.common.exceptions import SessionNotCreatedException
from selenium.webdriver.chrome.service import Service

from python.substrate.xdg_paths import data_home
from .cdp_ws import CDPSession
from .facade import ReadOnlyBrowser
from .linux_packages import DependencyError, _executable


def _listeners():
    rows = []
    for table in ('tcp', 'tcp6'):
        path = Path('/proc/net') / table
        if table == 'tcp6' and not path.exists(): continue  # IPv6 may be disabled.
        for line in path.read_text('ascii').splitlines()[1:]:
            fields = line.split()
            if fields[3] == '0A' and fields[1].endswith(':2406'):  # TCP_LISTEN, port 9222
                rows.append((fields[1].split(':')[0], fields[9]))
    return rows


def _owns_listener(process):
    rows = _listeners()
    if process.poll() is not None or len(rows) != 1 or rows[0][0] != '0100007F': return False
    expected = 'socket:[' + rows[0][1] + ']'
    for fd in Path('/proc', str(process.pid), 'fd').iterdir():
        try:
            if os.readlink(fd) == expected: return True
        except FileNotFoundError: pass  # A short-lived descriptor, not the listener.
    return False


class LinuxBrowser(ReadOnlyBrowser):
    def __init__(self, chrome_path, driver_path=None):
        self._process = self._driver = self._service = self._cdp = None
        self._owned, self._tabs = False, {}
        driver_path = driver_path or shutil.which('chromedriver')
        if not _executable(chrome_path):
            raise DependencyError('Не найден исполняемый Chrome или Chromium для браузерного чата.')
        if not _executable(driver_path):
            raise DependencyError('Не найден исполняемый ChromeDriver для браузерного чата.')
        if _listeners(): raise RuntimeError('9222 availability unknown; refusing launch')
        profile = data_home(os.environ) / 'Godot_AI_Profile'
        if profile.is_symlink(): raise ValueError('Dedicated profile must not be a link')
        profile.mkdir(mode=0o700, parents=True, exist_ok=True)
        args = [chrome_path, '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=9222',
                f'--user-data-dir={profile}', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding',
                '--disable-background-timer-throttling', '--disable-features=CalculateNativeWinOcclusion',
                '--start-minimized', '--no-first-run', 'about:blank']
        try:
            self._process = subprocess.Popen(args, close_fds=True)
            deadline = time.monotonic() + 20
            while not _owns_listener(self._process):
                if self._process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError('own Chrome debugger did not become ready')
                time.sleep(.1)
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open('http://127.0.0.1:9222/json/version', timeout=5) as response:
                url = json.load(response)['webSocketDebuggerUrl']
            if not re.fullmatch(r'ws://127\.0\.0\.1:9222/devtools/browser/[\w-]+', url):
                raise RuntimeError('Unexpected debugger address')
            self._cdp = CDPSession(url)
            rows = self._cdp.send_command('SystemInfo.getProcessInfo')['processInfo']
            if not any(row['type']=='browser' and row['id']==self._process.pid for row in rows):
                raise RuntimeError('debugger owner does not match own process')
            self._owned = True
            options = webdriver.ChromeOptions()
            options.binary_location = str(chrome_path)
            options.add_experimental_option('debuggerAddress', '127.0.0.1:9222')
            self._service = Service(executable_path=driver_path)
            try: self._driver = webdriver.Chrome(options=options, service=self._service)
            except SessionNotCreatedException as exc:
                if 'only supports Chrome version' in exc.msg:
                    raise DependencyError('Версия ChromeDriver не подходит к установленному браузеру.') from None
                raise
        except Exception:
            self.close()
            raise

    def read(self, target):
        if target not in self._tabs: raise ValueError('foreign target')
        # Page.navigate returns before the new document necessarily has a body.
        reply = self._cdp.send_command('Runtime.evaluate', {
            'expression': '({title:document.title,text:document.body?.textContent ?? ""})',
            'returnByValue': True,
        }, session_id=self._tabs[target])
        if 'exceptionDetails' in reply: raise RuntimeError('Owned document could not be read')
        return reply['result']['value']
