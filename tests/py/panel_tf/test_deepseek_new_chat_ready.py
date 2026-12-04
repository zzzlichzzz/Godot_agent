"""New-chat draft eligibility is inherited only from the same verified browser window."""
from types import SimpleNamespace

from flask import Flask, jsonify
import pytest

HOME = 'https://chat.deepseek.com/'
CONVERSATION = HOME + 'a/chat/s/verified-conversation'


class RouteOnlyDriver:
    current_url = CONVERSATION
    current_window_handle = 'owned-window'

    def execute_script(self, *args):
        pytest.fail('Readiness must not inspect the page before explicit Send')

    def find_elements(self, *args):
        pytest.fail('Readiness must not inspect the composer before explicit Send')


def restored_page():
    from python.substrate.assistant.saved_page import SavedPage
    from python.substrate.llm.browser import sites
    driver = RouteOnlyDriver()
    page = SavedPage()
    record = dict(id='saved', url=CONVERSATION, primed=True, transcript=[])
    assert page.restore(record, lambda: driver, lambda *_: False, sites.get_site('deepseek')) == ''
    assert page.deepseek_verified_session == (driver, 'owned-window')
    driver.current_url = HOME
    page.select('new', driver)
    return page, driver


def response(page, *, path='/chats/new', status=200, **fields):
    from python.channels.http.native_fields import present_live_input
    app = Flask(__name__)
    refs = SimpleNamespace(routes=SimpleNamespace(selected_page=page))
    with app.test_request_context(path, method='POST'):
        result = jsonify(dict(current_id='new', site_id='deepseek', **fields))
        result.status_code = status
        return present_live_input(result, refs).get_json()


def test_new_home_chat_inherits_the_verified_session_without_dom_inspection():
    page, _ = restored_page()
    assert not page.live_input_ready  # New selection is not a restored conversation.
    assert response(page)['live_input_ready'] is True
    assert 'live_input_ready' not in response(page, path='/chats/open')


@pytest.mark.parametrize('changed', ['unverified', 'driver', 'window', 'login', 'origin', 'conversation', 'dead'])
def test_unverified_or_changed_browser_never_grants_new_chat_draft_access(changed):
    page, driver = restored_page()
    if changed == 'unverified':
        page.deepseek_verified_session = None
    elif changed == 'driver':
        replacement = RouteOnlyDriver()
        replacement.current_url = HOME
        page.select('new', replacement)
    elif changed == 'window':
        driver.current_window_handle = 'foreign-window'
    elif changed == 'login':
        driver.current_url = HOME + 'sign_in'
    elif changed == 'origin':
        driver.current_url = 'https://chat.deepseek.com.example.invalid/'
    elif changed == 'conversation':
        driver.current_url = CONVERSATION
    else:
        driver.current_url = None
    assert 'live_input_ready' not in response(page)
    if changed == 'login':
        assert page.deepseek_verified_session is None
        driver.current_url = HOME
        assert 'live_input_ready' not in response(page)


@pytest.mark.parametrize('fields', [dict(error='failed'), dict(warning='history'), dict(history_only=True)])
def test_failed_or_history_only_response_cannot_enable_typing(fields):
    page, _ = restored_page()
    assert 'live_input_ready' not in response(page, **fields)
    assert 'live_input_ready' not in response(page, status=503)
    page.cid = 'another-chat'
    assert 'live_input_ready' not in response(page)
