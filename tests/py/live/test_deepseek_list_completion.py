"""Real layout, extracted text and CSS list labels; never visit a provider page."""
import os
from pathlib import Path

import pytest
from tests.py.browser.runtime_cases import references
# HTTP probes and differential captures can leave different cached package
# generations. Scope aliases AND package children, without relaxing ownership.
from tests.py.chat_k1.isolation import isolated_chat_native_generation


@pytest.fixture
def browser(tmp_path):
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    chrome = os.environ.get('GODOT_AGENT_CHROME_PATH')
    driver = os.environ.get('GODOT_AGENT_CHROMEDRIVER_PATH')
    if not all(p and Path(p).is_file() for p in (chrome, driver)):
        pytest.skip('Set local Chrome and ChromeDriver paths; no driver downloads')
    opts=webdriver.ChromeOptions();opts.binary_location=chrome
    for flag in ('--headless=new','--disable-background-networking','--no-first-run',
                 '--disable-sync','--disable-extensions','--proxy-server=127.0.0.1:1',f'--user-data-dir={tmp_path}/profile'):
        opts.add_argument(flag)
    with webdriver.Chrome(service=Service(driver),options=opts) as instance:
        instance.get('about:blank')
        yield instance


@pytest.mark.needs_live
def test_wrapped_markdown_list_needs_complete_text_and_layout(browser):
    with references() as native:
        from python.substrate.llm.parsers.deepseek_completion import complete
        parser=native['deepseek_parser'];browser.get('about:blank')
        browser.execute_script('''document.body.innerHTML='<div class="ds-markdown" style="width:280px;font:16px/20px sans-serif"><ol><li></li><li></li></ol><p><strong>===DONE===</strong></p></div>';
            for(const li of document.querySelectorAll('li')) li.textContent='1. Literal prefix '+ 'wrap here '.repeat(45);''')
        first=browser.execute_script(parser.JS_EXTRACT)
        assert '2. 1. Literal prefix' in first['text'] and first['blockHeight']>400
        assert complete(browser,first)
        assert not complete(browser,dict(first,text=first['text'].replace('1. Literal prefix','Literal prefix',1)))
        browser.execute_script("document.querySelector('.ds-markdown').style.paddingBottom='600px'")
        assert not complete(browser,browser.execute_script(parser.JS_EXTRACT))


@pytest.mark.needs_live
@pytest.mark.parametrize('done_first', [False, True])
@pytest.mark.parametrize('buttons', [('Копировать', 'Скачать'), ('Скопировано', 'Скачать')])
def test_action_toolbar_is_explained_without_ignoring_missing_answer(browser, buttons, done_first):
    import json
    from importlib import import_module
    from types import SimpleNamespace
    with references() as modules:
        from python.substrate.llm.parsers.deepseek_completion import complete
        from python.substrate.llm.parsers.panel_frame import classify
        native = modules['deepseek_parser']
        parser = modules['parser_base']
        raw = json.dumps({'action': 'create_file', 'path': 'res://latency_probe.gd',
                          'content': 'extends Node\n'}, separators=(',', ':'))
        browser.execute_script('''document.body.innerHTML=`
            <style>.ds-markdown {width:760px;font:16px/28px sans-serif}
            p {margin:0 0 16px}.md-code-block {margin-bottom:16px}
            .md-code-block-banner-wrap {height:40px;font:13px/40px sans-serif}
            .md-code-block-banner {display:flex;justify-content:space-between}
            pre {font:14px/22px monospace;margin:0;padding:16px;overflow:auto}</style>
            <div class="ds-markdown"><p>Проверка принята.</p>
            <div class="md-code-block"><div class="md-code-block-banner-wrap">
            <div class="md-code-block-banner"><span>agent_action</span><div>
            <span role="button"></span><span role="button"></span></div></div></div>
            <pre><span></span></pre></div><p>===DONE===</p></div>`.replace(/>\\s+</g,'><');
            document.querySelector('pre span').textContent=arguments[0];
            document.querySelectorAll('[role=button]').forEach((x,i)=>x.textContent=arguments[1][i]);
            if(arguments[2]) document.querySelector('.ds-markdown').insertBefore(
                document.querySelector('.ds-markdown > p:last-child'),document.querySelector('.md-code-block'));
        ''', raw, buttons, done_first)
        frame = browser.execute_script(native.JS_EXTRACT)
        assert frame['actionRaw'] == raw and frame['blockHeight'] > 170
        assert complete(browser, frame)
        # Use the actual two-snapshot delivery projection, not synthetic toolbar
        # strings: its exact accepted card must remain executable with either
        # real DONE order, and display neither a placeholder nor the marker.
        delivery = import_module('python.substrate.llm.parsers.deepseek_delivery')
        accepted = delivery.DeepSeekDelivery(browser).extract_answer(browser)
        canonical, visible, action, error, literal = classify('deepseek',
            SimpleNamespace(accepted_frame=accepted), accepted['text'], accepted['text'],
            json.loads(raw), parser)
        assert action == json.loads(raw) and error is None and not literal
        assert canonical.endswith('```\n===DONE===') and parser._has_done_marker(canonical)
        assert visible == 'Проверка принята.'

        browser.execute_script("const p=document.createElement('p');p.id='tail';p.textContent='Комментарий после карточки.';document.querySelector('.ds-markdown').append(p)")
        trailing = browser.execute_script(native.JS_EXTRACT)
        result = classify('deepseek', SimpleNamespace(accepted_frame=trailing),
                          trailing['text'], trailing['text'], json.loads(raw), parser)
        assert result[2] is None and result[3] == 'lost_proposal_boundary' and not result[4]
        browser.execute_script("document.querySelector('#tail').remove()")
        browser.execute_script("document.querySelector('pre span').textContent=arguments[0]", raw[:-8])
        assert not complete(browser, frame), 'Missing code bytes cannot be explained by toolbar chrome'
        browser.execute_script("document.querySelector('pre span').textContent=arguments[0]", raw)
        browser.execute_script("document.querySelector('pre').style.paddingBottom='600px'")
        assert not complete(browser, browser.execute_script(native.JS_EXTRACT))


@pytest.mark.needs_live
def test_plain_json_action_after_inline_code_prose_is_only_an_intent_candidate(browser):
    from types import SimpleNamespace
    with references() as modules:
        from python.substrate.llm.parsers.deepseek_plain_query import candidates
        native=modules['deepseek_parser']
        parser=modules['parser_base']
        from python.substrate.llm.parsers.panel_frame import classify
        html='''<div class="ds-markdown ds-assistant-message-main-content">
          <p><span>В проекте уже есть </span><code>src/scenes/main.tscn</code>
          <span> и </span><code>src/mini_game.gd</code><span> — посмотрю их, чтобы не дублировать.</span></p>
          <p><span>{"action":"read_file","paths":["res://project.godot","res://src/mini_</span><a href="https://game.gd/" target="_blank" rel="noreferrer"><span>game.gd</span></a><span>"],"max_chars":4000}</span></p>
          <p><span>===DONE===</span></p>
        </div>'''
        expected={'action':'read_file','paths':['res://project.godot','res://src/mini_game.gd'],'max_chars':4000}
        browser.execute_script('document.body.innerHTML=arguments[0]',html)
        frame=browser.execute_script(native.JS_EXTRACT)
        assert frame['actionRaw'] is None
        stream=browser.execute_script(native.JS_ANSWER_STREAM)
        action_json=parser._find_action_json_candidates(stream)
        assert len(action_json)==1
        action,error=parser.parse_action_json(action_json[0])
        assert error is None and action==expected
        classified=classify('deepseek',SimpleNamespace(accepted_frame=frame),
                            frame['text'],frame['text'],action,parser)
        assert classified[2] is None and classified[4] is True
        assert candidates(browser,frame)==[expected]

        quoted=html.replace('<p><span>{"action"','<blockquote><p><span>{"action"').replace(
            '</span></p>\n          <p><span>===DONE===','</span></p></blockquote>\n          <p><span>===DONE===')
        browser.execute_script('document.body.innerHTML=arguments[0]',quoted)
        assert candidates(browser,browser.execute_script(native.JS_EXTRACT))==[]

        code=html.replace('<p><span>{"action"','<p><code>{"action"').replace(
            '</span></p>\n          <p><span>===DONE===','</code></p>\n          <p><span>===DONE===')
        browser.execute_script('document.body.innerHTML=arguments[0]',code)
        assert candidates(browser,browser.execute_script(native.JS_EXTRACT))==[]

        trailing=html.replace('<p><span>===DONE===</span></p>',
                              '<p>Дополнительный комментарий после JSON.</p><p><span>===DONE===</span></p>')
        browser.execute_script('document.body.innerHTML=arguments[0]',trailing)
        assert candidates(browser,browser.execute_script(native.JS_EXTRACT))==[]


@pytest.mark.needs_live
@pytest.mark.parametrize('copy', ['Копировать', 'Скопировано'])
def test_real_wait_does_not_reuse_the_previous_action_after_dom_count_change(browser, copy):
    """Real JS/layout and wait; isolated HTML, no provider account or submission."""
    import json
    from importlib import import_module
    with references() as modules:
        native = modules['deepseek_parser']
        delivery = import_module('python.substrate.llm.parsers.deepseek_delivery')
        old = json.dumps(dict(action='create_file', path='res://main.gd', content='extends Node\n'))
        new = json.dumps(dict(action='create_scene', scene='res://main.tscn', root={'type':'Node2D'}))
        browser.execute_script('''document.body.innerHTML=`
            <style>.ds-markdown {width:760px;font:16px/28px sans-serif}
            p {margin:0 0 16px}.md-code-block {margin-bottom:16px}
            .md-code-block-banner-wrap {height:40px;font:13px/40px sans-serif}
            pre {font:14px/22px monospace;margin:0;padding:16px}</style>
            <div class="ds-markdown"><p>Создам скрипт.</p><div class="md-code-block">
            <div class="md-code-block-banner-wrap"><div class="md-code-block-banner">
            <span>agent_action</span><span role="button"></span><span>Скачать</span></div></div>
            <pre><code></code></pre></div><p>===DONE===</p></div>`.replace(/>\\s+</g,'><');
            document.querySelector('pre code').textContent=arguments[0];
            document.querySelector('[role=button]').textContent=arguments[1];
        ''', old, copy)
        parser = delivery.DeepSeekDelivery(browser)
        baseline = parser.extract_answer_snapshot(browser)
        assert baseline['actionRaw'] == old and copy in baseline['text']
        assert parser.count_answers(browser) == 1
        browser.execute_script('''const fresh=arguments[0]; window.changedAt=null;
            setTimeout(()=>{const x=document.createElement('div');x.className='ds-markdown';
                x.textContent='Ранее';document.body.insertBefore(x,document.querySelector('.ds-markdown'));},100);
            setTimeout(()=>{document.querySelector('pre code').textContent=fresh;
                document.querySelectorAll('.ds-markdown')[1].querySelector('p').textContent='Теперь создам сцену.';
                window.changedAt=performance.now();},8000);
        ''', new)
        result = parser.wait_for_new_answer(browser, 1, timeout=35, baseline=baseline)
        assert browser.execute_script('return window.changedAt') is not None
        assert result['actionRaw'] == new and parser.accepted_frame == result
