"""Measure the real wait/settle path without a provider session or wall clock."""
import json
from importlib import import_module

import pytest

from tests.py.browser.runtime_cases import Clock, references


def wait(use_delivery, monkeypatch, *, first='New answer\n===DONE===', changed=None,
         change_at=0, generating_until=0, raw=None, height=0, old=False, wrapped=False, stream=None,
         changed_raw=None, count_flicker=False):
    clock = Clock()

    class Driver:
        def execute_script(self, script, *args):
            text = changed if changed is not None and clock.now >= change_at else first
            if script == deepseek_parser.JS_EXTRACT:
                action = changed_raw if changed_raw is not None and clock.now >= change_at else raw
                return dict(text=text, actionRaw=action, error=None, blockHeight=height)
            if script == deepseek_parser.JS_IS_GENERATING:
                return clock.now < generating_until
            if 'range.getClientRects()' in script:
                return wrapped
            if script == deepseek_parser.JS_COUNT_ANSWERS:
                if count_flicker and .1 <= clock.now and (count_flicker == 'persistent' or clock.now < 10):
                    return 2
                return 1 if old and text == first else 2
            if script == deepseek_parser.JS_ANSWER_LEN:
                return len(text)
            if script in (deepseek_parser.JS_ANSWER_STREAM, deepseek_parser.JS_ANSWER_PREVIEW):
                return text if stream is None else stream
            return None

    with references() as modules, monkeypatch.context() as mp:
        deepseek_parser = modules['deepseek_parser']
        mp.setattr(modules['parser_base'], 'time', clock)
        mp.setattr(deepseek_parser, 'time', clock)
        driver = Driver()
        if use_delivery:
            delivery = import_module('python.substrate.llm.parsers.deepseek_delivery')
            parser = delivery.DeepSeekDelivery(driver)
        else:
            parser = deepseek_parser.DeepSeekParser()
        result = parser.wait_for_new_answer(driver, 1, timeout=120,
                                            baseline={'text': first if old else 'old',
                                                      'actionRaw': raw if old else None})
    return result, clock


def test_idle_text_with_done_avoids_full_reference_settle_delay(monkeypatch):
    before, reference = wait(False, monkeypatch)
    after, delivery = wait(True, monkeypatch)
    assert after == before
    assert reference.sleeps.count(2.0) == 2
    assert reference.now == pytest.approx(4.4)
    assert delivery.now == pytest.approx(1.0)


@pytest.mark.parametrize('opts', [
    {'first': 'New answer without marker'},
    {'generating_until': 0.75, 'changed': 'Final answer\n===DONE===', 'change_at': 0.75},
    {'changed': 'Updated DOM\n===DONE===', 'change_at': 0.1},
    {'raw': '{"action":"read_file","path":"res://main.gd"}'},
    {'old': True, 'changed': 'Actual new answer\n===DONE===', 'change_at': 0.7},
])
def test_uncertain_or_structured_output_is_not_released_early(monkeypatch, opts):
    result, clock = wait(True, monkeypatch, **opts)
    assert result['text'] == opts.get('changed', opts.get('first', 'New answer\n===DONE==='))
    if not opts.get('old'):
        assert 2.0 in clock.sleeps


def test_rendered_read_after_done_measures_real_json_not_placeholder(monkeypatch):
    text='Проверю файлы.\n===DONE===\n[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
    raw='{\n  "action": "read_file",\n  "paths": [\n    "res://a.gd",\n    "res://b.gd"\n  ]\n}'
    opts=dict(first=text,raw=raw,height=155)
    before,slow=wait(False,monkeypatch,**opts)
    after,fast=wait(True,monkeypatch,**opts)
    assert before==after and slow.now>=20 and fast.now<1.5 and 2.5 not in fast.sleeps


@pytest.mark.parametrize('toolbar', ['agent_actionКопироватьСкачать', 'agent_actionСкопированоСкачать'])
def test_done_before_actual_action_toolbar_does_not_add_twenty_seconds(monkeypatch, toolbar):
    mark = '[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
    text = 'Проверю файлы.\n===DONE===\n'+toolbar+'\n'+mark
    raw = '{"action":"list_files","max_depth":2}'
    before, slow = wait(False, monkeypatch, first=text, raw=raw, height=180, wrapped=True)
    after, fast = wait(True, monkeypatch, first=text, raw=raw, height=180, wrapped=True)
    assert before['actionRaw'] == after['actionRaw'] == raw
    assert after['text'] == 'Проверю файлы.\n===DONE===\n'+mark
    assert slow.now >= 20 and fast.now < 1.5 and 2.5 not in fast.sleeps
    _, guarded = wait(True, monkeypatch, first=text, raw=raw, height=180)
    assert guarded.now >= 20, 'Toolbar-looking prose alone is not completion evidence'


@pytest.mark.parametrize('action', [
    {'action': 'create_file', 'path': 'res://new.gd', 'content': 'extends Node\n'},
    {'action': 'patch_file', 'path': 'res://main.gd', 'search': 'old', 'replace': 'new'},
    {'action': 'plan', 'steps': [
        {'action': 'create_file', 'path': 'res://new.gd', 'content': 'extends Node\n'}]},
    {'action': 'transaction', 'operations': [
        {'action': 'create_file', 'path': 'res://new.gd', 'content': 'extends Node\n'}]},
])
def test_complete_write_frame_does_not_wait_for_absent_dom_bytes(monkeypatch, action):
    text = 'Предлагаю изменение.\n===DONE===\n[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
    opts = dict(first=text, raw=json.dumps(action, ensure_ascii=False, indent=2), height=155)
    before, slow = wait(False, monkeypatch, **opts)
    after, fast = wait(True, monkeypatch, **opts)
    assert before == after
    print(f"{action['action']}: reference={slow.now:.1f}s delivery={fast.now:.1f}s")
    assert fast.now < 1.5 and 2.5 not in fast.sleeps


def test_changing_action_is_verified_even_when_prose_is_unchanged(monkeypatch):
    text = 'Предлагаю изменение.\n===DONE===\n[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
    first = json.dumps({'action': 'create_file', 'path': 'res://old.gd', 'content': 'old'})
    final = json.dumps({'action': 'create_file', 'path': 'res://new.gd', 'content': 'new'})
    result, clock = wait(True, monkeypatch, first=text, raw=first, changed_raw=final, change_at=0.1)
    assert result['actionRaw'] == final and 2.0 in clock.sleeps


@pytest.mark.parametrize('count_flicker', [False, True, 'persistent'])
@pytest.mark.parametrize('toolbar', ['agent_actionКопироватьСкачать', 'agent_actionСкопированоСкачать'])
def test_previous_action_toolbar_is_not_a_new_answer(monkeypatch, toolbar, count_flicker):
    mark = '[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
    old = 'Создам скрипт.\n'+toolbar+'\n'+mark+'\n===DONE==='
    previous = json.dumps(dict(action='create_file', path='res://main.gd', content='extends Node\n'))
    following = json.dumps(dict(action='create_scene', scene='res://main.tscn', root={'type': 'Node2D'}))
    result, clock = wait(True, monkeypatch, first=old, raw=previous, old=True,
                         changed='Теперь создам сцену.\n'+mark+'\n===DONE===',
                         changed_raw=following, change_at=20, generating_until=.1,
                         count_flicker=count_flicker)
    assert result['actionRaw'] == following, 'The previous committed script is not this turn’s answer'
    assert clock.now >= 20
    assert clock.now < 25, 'Rejecting a stale frame must not restart count detection and add a watchdog delay'


@pytest.mark.parametrize('raw', [
    '{"action":"create_file","content":',
    '{"action":"create_file","action":"read_file"}',
    '{"action":"create_file","content":NaN}',
    '{"action":"unknown_operation"}',
    '{"action":"create_file","content_ref":"BODY"}',
    '[]',
])
def test_done_does_not_bypass_incomplete_or_ambiguous_action(raw):
    with references():
        from python.substrate.llm.parsers.deepseek_completion import complete
        frame = dict(text='Предлагаю изменение.\n===DONE===\n'
                     '[color=#888888]— агент предлагает действие (см. ниже) —[/color]',
                     actionRaw=raw, blockHeight=0)
        assert not complete(None, frame)


def test_wrapped_prose_needs_positive_layout_evidence(monkeypatch):
    opts=dict(first='Длинный ответ. '*260+'\n===DONE===',height=420)
    guarded,slow=wait(True,monkeypatch,**opts)
    after,fast=wait(True,monkeypatch,**opts,wrapped=True)
    assert guarded==after and slow.now>=20 and fast.now<1.5


@pytest.mark.parametrize('tag', ['b', 'i'])
def test_visible_done_on_its_own_emphasized_line(monkeypatch, tag):
    opts = dict(first=f'Краткий вывод.\n[{tag}]===DONE===[/{tag}]', stream='Краткий вывод.\n===DONE===')
    result, clock = wait(True, monkeypatch, **opts)
    assert result['text'] == opts['first'] and clock.now < 1.5
    for tail in ('ещё текст', '[/code]'):
        _, slow = wait(True, monkeypatch, first=opts['first']+tail)
        assert 2.0 in slow.sleeps
