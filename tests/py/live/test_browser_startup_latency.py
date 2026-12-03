"""Measure owned Chrome startup separately from first provider navigation."""
import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

import pytest

from python.substrate.assistant.chat_navigation import navigate
from python.substrate.llm.browser import facade
from python.substrate.llm.browser.windows_driver import cached_driver


@pytest.mark.needs_live
@pytest.mark.parametrize('explicit_driver', [True, False])
def test_owned_browser_start_and_first_navigation(monkeypatch, tmp_path, explicit_driver):
    chrome = os.environ.get('GODOT_AGENT_CHROME_PATH')
    driver = os.environ.get('GODOT_AGENT_CHROMEDRIVER_PATH')
    if sys.platform != 'win32' or not chrome or not driver:
        pytest.skip('Windows Chrome and matching driver required')
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    profile = tmp_path / ('Godot_AI_Profile_B1_' + uuid4().hex)
    profile.mkdir()
    timings = {}
    wait, attach = facade._wait_for_debug_port, facade.webdriver.Chrome

    def ready(*args, **kwargs):
        began = time.monotonic()
        result = wait(*args, **kwargs)
        timings['debug_ready_ms'] = round((time.monotonic()-began)*1000, 1)
        return result

    def attached(*args, **kwargs):
        began = time.monotonic()
        result = attach(*args, **kwargs)
        timings['driver_attach_ms'] = round((time.monotonic()-began)*1000, 1)
        return result

    monkeypatch.setattr(facade, '_wait_for_debug_port', ready)
    monkeypatch.setattr(facade.webdriver, 'Chrome', attached)
    began = time.monotonic()
    selected = driver if explicit_driver else cached_driver(chrome)
    if not explicit_driver:
        assert selected and Path(selected).samefile(driver)
    with facade.ReadOnlyBrowser(chrome, selected, live_profile=profile) as owner:
        timings['browser_total_ms'] = round((time.monotonic()-began)*1000, 1)
        assert owner._owned and owner._process.poll() is None
        began = time.monotonic()
        assert navigate(owner._driver, 'https://chat.deepseek.com/')
        timings['first_navigation_ms'] = round((time.monotonic()-began)*1000, 1)
        timings['provider_origin_loaded'] = owner._driver.current_url.startswith('https://chat.deepseek.com/')
        timings['document_state'] = owner._driver.execute_script('return document.readyState')
    timings['explicit_driver'] = explicit_driver
    (tmp_path / 'browser-startup.json').write_text(json.dumps(timings, indent=2), 'utf-8')
    print(json.dumps(timings, sort_keys=True))
    assert timings['provider_origin_loaded'], 'Owned navigation did not reach the provider'
    # Record measured cost, not an ungrounded universal network-time budget.
    assert timings['browser_total_ms'] > 0 and timings['driver_attach_ms'] > 0
    assert timings['browser_total_ms'] < 5000, 'A warm compatible cache still incurred online discovery delay'
