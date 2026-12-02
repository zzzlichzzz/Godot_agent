"""Real keyboard events on a local composer; never visit a provider page."""
import pytest

from tests.py.browser.runtime_cases import references
from .test_deepseek_list_completion import browser


class LocalComposer:
    """Keep the real WebDriver/DOM, substituting only the offline test URL."""
    current_url = 'https://chat.deepseek.com/'

    def __init__(self, driver):
        self.driver = driver

    def __getattr__(self, name):
        return getattr(self.driver, name)


@pytest.mark.needs_live
def test_keyboard_mirror_preserves_unicode_newlines_and_actual_draft(browser):
    with references():
        from python.substrate.llm.parsers.deepseek_delivery import DeepSeekDelivery
        browser.execute_script('''
            document.body.innerHTML='<textarea id="chat-input"></textarea>';
            window.events={input:0,trusted:0,keydown:0,bareEnter:0};
            const el=document.querySelector('textarea');
            el.addEventListener('input',e=>{events.input++;if(e.isTrusted)events.trusted++});
            el.addEventListener('keydown',e=>{
                events.keydown++;
                if(e.key==='Enter'&&!e.shiftKey)events.bareEnter++;
            });
        ''')
        driver = LocalComposer(browser)
        parser = DeepSeekDelivery(driver)
        field = browser.find_element('id', 'chat-input')

        def mirror(text):
            assert parser.mirror_input(driver, text, prefer_url=driver.current_url)
            assert field.get_attribute('value') == text
            return browser.execute_script('return {...events}')

        first = mirror('Черновик\nGodot Ω')
        second = mirror('Черновик\nGodot Ω!')
        assert second['input'] == first['input'] + 1
        assert mirror('Черновик\nGodot Ω!') == second
        field.send_keys(' manual edit')  # A cached acknowledgement cannot replace DOM read-back.
        mirror('Черновик\nмир')
        final = mirror('')
        assert final['keydown'] > 0 and final['input'] == final['trusted'] > 0
        assert final['bareEnter'] == 0
