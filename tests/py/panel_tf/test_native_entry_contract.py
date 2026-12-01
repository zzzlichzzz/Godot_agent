"""T-F.5 entry selection, rollback assets and frozen lifecycle contract."""
from configparser import ConfigParser
import hashlib
from pathlib import Path

import pytest
from tests.py.panel_tf.source_inputs import before_input_hint, before_relative_plugin, revised_entry_fact


ROOT = Path(__file__).resolve().parents[3]


def test_native_plugin_entry_is_selected():
    config = ConfigParser()
    config.read(ROOT / 'plugin.cfg', encoding='utf-8')
    entry = config['plugin']['script'].strip('"')
    assert entry == 'editor/native/agent_entry.gd'
    assert (ROOT / entry).is_file()


@pytest.mark.parametrize('path,digest', [
    ('editor/native/agent_entry.gd',
     'fea207f0296d429d372a9465c854cee3480b97da2ca5d09150357460a832f31f'),
    ('plugin.gd',
     'c20fc1628bd17f63e05fe2a2120aab3cc99471161bf7074d4d1d5b50ceba7886'),
    ('editor/t1_panel.gd',
     '354e15371f77870f5ebfe0427923a8a49a859fc0c439c76c66bd0ef701bbaf9e'),
])
def test_native_and_rollback_assets_remain_byte_exact(path, digest):
    raw = (ROOT / path).read_bytes()
    if path == 'editor/native/agent_entry.gd':
        raw = before_input_hint(path, raw)
        digest = revised_entry_fact(dict(path=path, bytes=24233, sha256=digest), raw)['sha256']
    elif path == 'plugin.gd':
        raw = before_relative_plugin(raw)
    assert hashlib.sha256(raw).hexdigest() == digest


@pytest.mark.parametrize('drift', [b'X', b'\n', b'# unrelated change\n'])
def test_relative_plugin_revision_rejects_unreviewed_source_bytes(drift):
    with pytest.raises(ValueError):
        before_relative_plugin((ROOT / 'plugin.gd').read_bytes() + drift)


def test_relative_plugin_revision_preserves_every_other_byte():
    current = (ROOT / 'plugin.gd').read_bytes()
    previous = before_relative_plugin(current)
    for path in (b'editor/core/lifecycle.gd', b'editor/t1_panel.gd'):
        previous = previous.replace(b'preload("res://addons/godot_agent/' + path + b'")',
                                    b'preload("' + path + b'")', 1)
    assert previous == current


@pytest.mark.parametrize('drift',[b'\n',b' ',b'\r\n'])
def test_enter_hint_revision_rejects_unreviewed_source_bytes(drift):
    path='editor/native/agent_entry.gd'
    fact=dict(path=path,bytes=24233,sha256='fea207f0296d429d372a9465c854cee3480b97da2ca5d09150357460a832f31f')
    raw=(ROOT/path).read_bytes()
    with pytest.raises(ValueError):
        revised_entry_fact(fact,before_input_hint(path,raw+drift))


def test_enter_hint_revision_keeps_the_original_fixture_pin():
    path='editor/native/agent_entry.gd'
    raw=(ROOT/path).read_bytes()
    with pytest.raises(ValueError,match='preimage'):
        revised_entry_fact(dict(path=path,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()),before_input_hint(path,raw))


def test_fixture_import_boundary_is_empty_file():
    assert (ROOT / 'fixtures/.gdignore').read_bytes() == b''


def test_native_activation_reports_real_dock_not_a_placeholder():
    source = (ROOT / 'editor/native/agent_entry.gd').read_text('utf-8')
    assert 'func _report_entry_ready()' in source
    assert '"да" if _dock != null else "нет"' in source
    assert 'add_control_to_dock(DOCK_SLOT_RIGHT_UL, _dock)' in source
