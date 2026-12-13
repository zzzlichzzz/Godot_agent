"""Real owned Chrome recovery when positive process-exit evidence arrives late."""
import time
import sys

import pytest

from .test_owned_tab_recovery import binaries, test_new_chat_after_closing_monitored_tab_then_last_window as recover
from tests.py.transfer_t1.conftest import isolated_chat_native_generation, extra_aliases


@pytest.mark.needs_live
def test_owned_last_window_recovery_waits_for_delayed_exit_proof(binaries, tmp_path, monkeypatch):
    from python.substrate.llm.browser import facade
    from python.substrate.llm.browser import linux_owner
    module, name = (linux_owner, 'LinuxBrowser') if sys.platform == 'linux' else (facade, 'ReadOnlyBrowser')
    original = getattr(module, name)
    processes = []

    class DelayedExit:
        """Delay positive evidence only: never report exit before the real child exits."""
        def __init__(self, process):
            self.process, self.observed_exit, self.proved = process, None, False

        def poll(self):
            code = self.process.poll()
            if code is None:
                return None
            if self.observed_exit is None:
                self.observed_exit = time.monotonic()
            if time.monotonic() - self.observed_exit < 3.5:
                return None
            self.proved = True
            return code

        def __getattr__(self, name):
            return getattr(self.process, name)

    class ObservedBrowser(original):
        def __init__(self, *args, **kwargs):
            if processes:
                assert processes[-1].proved, 'A replacement started without owned-process exit proof'
            super().__init__(*args, **kwargs)
            self._process = DelayedExit(self._process)
            processes.append(self._process)

    monkeypatch.setattr(module, name, ObservedBrowser)
    recover(binaries, tmp_path, monkeypatch)
    assert len(processes) == 2 and processes[0].proved
