"""Dead transports do not prove owned-browser exit; recovery shares navigation's deadline."""
from types import SimpleNamespace

import pytest
from selenium.common.exceptions import WebDriverException

from python.kernel.errors import AppError
from tests.py.chat_k1.isolation import isolated_chat_native_generation


class Clock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        assert seconds > 0
        self.sleeps.append(seconds)
        self.now += seconds


class DeadDriver:
    @property
    def window_handles(self):
        raise WebDriverException('PRIVATE_CANARY: broken transport')


@pytest.fixture
def shutdown(monkeypatch):
    from python.substrate.assistant import chat_navigation, interactive_gateway
    clock = Clock()
    monkeypatch.setattr(chat_navigation, 'time', clock)
    monkeypatch.setattr(interactive_gateway, 'time', clock, raising=False)
    process = SimpleNamespace(poll=lambda: None)
    cdp = SimpleNamespace(is_alive=lambda: False)
    return SimpleNamespace(clock=clock, owner=SimpleNamespace(_process=process, _cdp=cdp),
                           navigation=chat_navigation, gateway=interactive_gateway)


def prepare(shutdown, timeout):
    return shutdown.navigation.prepare_window(shutdown.owner, DeadDriver(), None,
                                               deadline=shutdown.clock.monotonic() + timeout)


def test_owned_process_can_finish_after_old_grace_within_navigation_deadline(shutdown):
    shutdown.owner._process.poll = lambda: 0 if shutdown.clock.now >= 4 else None
    assert prepare(shutdown, 6) is False
    assert 4 <= shutdown.clock.now < 6


@pytest.mark.parametrize('timeout', [0, .25, 1, 3])
def test_dead_transports_and_running_process_never_grant_relaunch(shutdown, timeout):
    with pytest.raises(AppError) as error:
        prepare(shutdown, timeout)
    assert error.value.kind == 'unavailable'
    assert 'PRIVATE_CANARY' not in error.value.message
    assert shutdown.clock.now == pytest.approx(timeout)
    assert not shutdown.clock.sleeps or max(shutdown.clock.sleeps) <= .1


def test_empty_owned_window_list_proves_no_pages_without_wait(shutdown):
    driver = SimpleNamespace(window_handles=[])
    assert shutdown.navigation.prepare_window(shutdown.owner, driver, None, deadline=.5) is False
    assert shutdown.clock.sleeps == []


@pytest.mark.parametrize('targets', [[], [{'type': 'service_worker'}]])
def test_live_owned_cdp_can_prove_no_pages_without_wait(shutdown, targets):
    calls = []
    shutdown.owner._cdp.is_alive = lambda: True
    def query(command, *, timeout):
        calls.append((command, timeout))
        return {'targetInfos': targets}
    shutdown.owner._cdp.send_command = query
    assert prepare(shutdown, .5) is False
    assert calls == [('Target.getTargets', .5)] and shutdown.clock.sleeps == []


@pytest.mark.parametrize('query_fails', [False, True])
def test_live_page_or_failed_cdp_query_does_not_prove_exit(shutdown, query_fails):
    shutdown.owner._cdp.is_alive = lambda: True
    def query(command, *, timeout):
        assert command == 'Target.getTargets' and timeout == .4
        if query_fails:
            raise RuntimeError('PRIVATE_CANARY')
        return {'targetInfos': [{'type': 'page'}]}
    shutdown.owner._cdp.send_command = query
    with pytest.raises(AppError, match='Потеряно соединение'):
        prepare(shutdown, .4)
    assert shutdown.clock.now == pytest.approx(.4)


def test_cdp_query_time_is_part_of_same_deadline(shutdown):
    shutdown.owner._cdp.is_alive = lambda: True
    def query(command, *, timeout):
        assert timeout == .5
        shutdown.clock.sleep(timeout)
        raise RuntimeError('PRIVATE_CANARY')
    shutdown.owner._cdp.send_command = query
    with pytest.raises(AppError):
        prepare(shutdown, .5)
    assert shutdown.clock.sleeps == [.5]


def test_expired_budget_does_not_query_or_sleep(shutdown):
    shutdown.owner._cdp.is_alive = lambda: True
    with pytest.raises(AppError):
        prepare(shutdown, 0)
    assert shutdown.clock.sleeps == []


def test_already_exited_process_needs_no_transport_query_or_wait(shutdown):
    shutdown.owner._process.poll = lambda: 0
    assert prepare(shutdown, 0) is False
    assert shutdown.clock.sleeps == []


@pytest.mark.parametrize('exit_after', [4, None])
@pytest.mark.parametrize('initial_delay', [0, 1])
def test_gateway_relaunches_only_its_exited_owner_with_remaining_budget(shutdown, monkeypatch, exit_after, initial_delay):
    from python.substrate.llm import runtime_owner
    from python.substrate.llm.browser.facade import ReadOnlyBrowser
    old = object.__new__(ReadOnlyBrowser)
    old._owned, old._process, old._cdp = True, shutdown.owner._process, shutdown.owner._cdp
    old._driver = DeadDriver()
    old._process.poll = lambda: 0 if exit_after is not None and shutdown.clock.now >= exit_after else None
    new = object.__new__(ReadOnlyBrowser)
    new._owned, new._process, new._driver = True, SimpleNamespace(poll=lambda: None), object()
    gateway = object.__new__(shutdown.gateway.InteractiveGateway)
    gateway._owned_browser = old
    events = []
    def ensure(timeout):
        events.append(('ensure', timeout))
        if gateway._owned_browser is old:
            if initial_delay:
                shutdown.clock.sleep(initial_delay)
            return old._driver
        assert old._process.poll() == 0
        gateway._owned_browser = new
        return new._driver
    def close():
        assert old._process.poll() == 0
        events.append(('close', shutdown.clock.now))
        gateway._owned_browser = None
    monkeypatch.setattr(gateway, '_ensure_browser', ensure)
    monkeypatch.setattr(gateway, 'close', close)
    monkeypatch.setitem(runtime_owner._holder, 'owner', old)
    if exit_after is None:
        with pytest.raises(RuntimeError, match='Потеряно соединение'):
            gateway.wait_driver(timeout=6)
        assert events == [('ensure', 6)]
        assert gateway._owned_browser is old
    else:
        assert gateway.wait_driver(timeout=6) is new._driver
        assert events[0] == ('ensure', 6) and events[1][0] == 'close'
        assert events[1][1] >= 4
        assert 0 < events[2][1] <= 2.01
    assert shutdown.clock.now <= 6


def test_gateway_never_starts_replacement_after_cleanup_exhausts_budget(shutdown, monkeypatch):
    gateway = object.__new__(shutdown.gateway.InteractiveGateway)
    driver = object()
    gateway._owned_browser = shutdown.owner
    calls = []
    monkeypatch.setattr(gateway, 'current_driver', lambda: driver)
    def ensure(timeout):
        calls.append(timeout)
        shutdown.clock.sleep(5)
        return driver
    def prepare(owner, actual, bound, *, deadline):
        assert owner is shutdown.owner and actual is driver and deadline == 6
        return False  # Positive absence/exit proof; cleanup still consumes the remaining budget.
    monkeypatch.setattr(gateway, '_ensure_browser', ensure)
    monkeypatch.setattr(gateway, 'close', lambda: shutdown.clock.sleep(1))
    monkeypatch.setattr(shutdown.navigation, 'prepare_window', prepare)
    with pytest.raises(RuntimeError, match='Ожидание браузера завершено'):
        gateway.wait_driver(timeout=6)
    assert calls == [6] and shutdown.clock.now == 6
