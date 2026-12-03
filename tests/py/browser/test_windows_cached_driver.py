"""Resolve only Selenium's existing driver cache before its online fallback."""
from types import SimpleNamespace

import pytest
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.selenium_manager import SeleniumManager

from python.substrate.assistant import interactive_gateway
from python.substrate.llm import runtime_owner
from python.substrate.llm.browser import facade


@pytest.mark.parametrize('cache', ['match', 'missing', 'error', 'other-browser'])
def test_windows_gateway_uses_offline_cache_before_online_lookup(tmp_path, monkeypatch, cache):
    chrome = tmp_path / 'chrome.exe'
    driver = tmp_path / 'chromedriver.exe'
    chrome.touch()
    driver.touch()
    monkeypatch.setenv('GODOT_AGENT_CHROME_PATH', str(chrome))
    monkeypatch.delenv('GODOT_AGENT_CHROMEDRIVER_PATH', raising=False)
    monkeypatch.setattr(interactive_gateway, 'sys', SimpleNamespace(platform='win32'))
    lookups, launches = [], []

    def resolve(self, args):
        lookups.append(args)
        if cache == 'error':
            raise WebDriverException('SYNTHETIC-cache-unavailable')
        return {'driver_path': str(driver if cache != 'missing' else tmp_path / 'absent.exe'),
                'browser_path': str(chrome if cache != 'other-browser' else tmp_path / 'other.exe')}

    monkeypatch.setattr(SeleniumManager, 'binary_paths', resolve)
    monkeypatch.setattr(facade, 'ReadOnlyBrowser', lambda *args: launches.append(args) or object())
    monkeypatch.setattr(runtime_owner, 'bind_owner', lambda owner: None)
    monkeypatch.setattr(runtime_owner, 'wait_driver', lambda **kw: 'owned-test-driver')
    gateway = interactive_gateway.InteractiveGateway(tmp_path, tmp_path / 'state', tmp_path / 'addon')
    assert gateway._ensure_browser() == 'owned-test-driver'
    assert launches == [(str(chrome), str(driver) if cache == 'match' else None)]
    assert lookups == [['--browser', 'chrome', '--browser-path', str(chrome), '--offline', '--avoid-stats']]


def test_explicit_driver_bypasses_discovery(tmp_path, monkeypatch):
    chrome = tmp_path / 'chrome.exe'
    chrome.touch()
    explicit = str(tmp_path / 'user-driver.exe')
    monkeypatch.setenv('GODOT_AGENT_CHROME_PATH', str(chrome))
    monkeypatch.setenv('GODOT_AGENT_CHROMEDRIVER_PATH', explicit)
    monkeypatch.setattr(interactive_gateway, 'sys', SimpleNamespace(platform='win32'))
    monkeypatch.setattr(SeleniumManager, 'binary_paths', lambda *args: pytest.fail('explicit driver rediscovered'))
    calls = []
    monkeypatch.setattr(facade, 'ReadOnlyBrowser', lambda *args: calls.append(args) or object())
    monkeypatch.setattr(runtime_owner, 'bind_owner', lambda owner: None)
    monkeypatch.setattr(runtime_owner, 'wait_driver', lambda **kw: 'owned-test-driver')
    gateway = interactive_gateway.InteractiveGateway(tmp_path, tmp_path / 'state', tmp_path / 'addon')
    assert gateway._ensure_browser() == 'owned-test-driver'
    assert calls == [(str(chrome), explicit)]
