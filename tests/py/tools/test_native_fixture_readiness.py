"""Readiness must identify the requested scene, not an initial blank editor."""
from types import SimpleNamespace

import pytest

from tests.py.live import test_editor_branch_live as bridge


@pytest.mark.parametrize('initial', [
    None,
    {},
    {'open_scenes': []},
    {'open_scenes': [{'path': '', 'active': False}]},
    {'open_scenes': [{'path': 'res://other.tscn', 'active': True}]},
    {'open_scenes': [{'path': bridge.SCENE_RES, 'active': False}]},
    {'open_scenes': [{'path': bridge.SCENE_RES, 'active': True}, {'path': ''}]},
])
def test_scene_wait_requires_requested_sole_active_scene(initial, monkeypatch):
    ready = {'open_scenes': [{'path': bridge.SCENE_RES, 'active': True}]}
    responses = iter((initial, ready))
    calls = []

    def read(verb):
        calls.append(verb)
        return next(responses)

    monkeypatch.setattr(bridge.time, 'sleep', lambda _: None)
    assert bridge._wait_scene(SimpleNamespace(call=read)) is ready
    assert calls == ['editor_state', 'editor_state']


def test_scene_wait_retains_bounded_timeout(monkeypatch):
    blank = {'open_scenes': [{'path': '', 'active': False}]}
    ticks = iter((0, 0, bridge.SCENE_TIMEOUT + 1))
    monkeypatch.setattr(bridge.time, 'monotonic', lambda: next(ticks))
    monkeypatch.setattr(bridge.time, 'sleep', lambda _: None)
    assert bridge._wait_scene(SimpleNamespace(call=lambda _: blank)) is blank
