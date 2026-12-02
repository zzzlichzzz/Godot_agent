"""Only the reviewed notice reset may extend the existing source proof chain."""
import hashlib
from pathlib import Path

import pytest

from .source_inputs import LOADING_NOTICE, SECONDARY_SURFACES, _before_revision


ROOT = Path(__file__).resolve().parents[3]
PATH = 'editor/native/agent_start_screen.gd'


def test_loading_notice_revision_restores_exact_existing_pin_and_one_line_only():
    assert set(LOADING_NOTICE) == {PATH}
    assert LOADING_NOTICE[PATH]['before'] == SECONDARY_SURFACES[PATH]['after']
    current = (ROOT / PATH).read_bytes()
    previous = _before_revision(LOADING_NOTICE, PATH, current)
    anchor = b'func show_loading(text: String) -> void:\r\n\tif not is_loading():\r\n'
    assert previous.count(anchor) == 1
    assert current == previous.replace(anchor, anchor + b'\t\tset_status("")\r\n', 1)
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == LOADING_NOTICE[PATH]['before']


@pytest.mark.parametrize('drift', ['append', 'same-size', 'line-endings'])
def test_loading_notice_revision_refuses_unreviewed_bytes(drift):
    current = (ROOT / PATH).read_bytes()
    changed = {'append': current + b'\n', 'same-size': b'#' + current[1:],
               'line-endings': current.replace(b'\r\n', b'\n')}[drift]
    with pytest.raises(ValueError, match='Unexpected source input'):
        _before_revision(LOADING_NOTICE, PATH, changed)


def test_loading_notice_revision_refuses_rebound_preimage_and_broken_hunks():
    current = (ROOT / PATH).read_bytes()
    for change in ({'before': [0, '0' * 64]}, {'reverse': []}):
        broken = {PATH: dict(LOADING_NOTICE[PATH], **change)}
        with pytest.raises(ValueError, match='Unexpected source preimage'):
            _before_revision(broken, PATH, current)
