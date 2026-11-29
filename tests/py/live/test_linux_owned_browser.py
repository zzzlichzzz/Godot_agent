"""Native Linux acceptance in a temporary profile, with no website account or network navigation."""
import os
from pathlib import Path
import sys
import time

import pytest


@pytest.mark.needs_live
def test_linux_owns_its_browser_and_refuses_foreign_listener(tmp_path, monkeypatch):
    if sys.platform != 'linux' or not os.environ.get('DISPLAY'):
        pytest.skip('Linux graphical session required')
    from python.runtime.chrome_paths import configure_chrome_env
    from python.substrate.assistant.interactive_gateway import InteractiveGateway
    from python.substrate.llm.browser.linux_owner import LinuxBrowser, _owns_listener

    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path/'профиль'))
    chrome = configure_chrome_env()
    assert chrome, 'Chrome or Chromium required'
    gateway = InteractiveGateway(tmp_path/'project', tmp_path/'state', Path(__file__).resolve().parents[3])
    page = tmp_path/'local.html'; page.write_text('<title>Linux probe</title><p>owned tab</p>', 'utf-8')
    try:
        assert gateway.wait_driver() is gateway.current_driver()
        owner = gateway._owned_browser; process = owner._process
        assert _owns_listener(process)
        with pytest.raises(RuntimeError, match='9222 availability'):
            LinuxBrowser(chrome, os.environ.get('GODOT_AGENT_CHROMEDRIVER_PATH'))
        tab = owner.open(page.as_uri()); deadline = time.monotonic()+5
        while owner.read(tab)['title'] != 'Linux probe' and time.monotonic() < deadline: time.sleep(.05)
        assert owner.read(tab) == {'title':'Linux probe', 'text':'owned tab'}
        owner.close_tab(tab)
    finally:
        gateway.close()
    assert process.poll() is not None
