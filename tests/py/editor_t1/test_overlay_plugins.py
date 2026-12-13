"""A project-local plugin outside addons must not block isolated native planning."""
from pathlib import Path

import pytest

from python.kernel.errors import AppError
from python.substrate.engine.overlay_plugins import OverlaySettings

ROOT = Path(__file__).resolve().parents[3]
PROJECT = ROOT / 'fixtures/corpus/assistant/write/cases/editor_plugins_project.godot'


@pytest.mark.parametrize('eol', [b'\n', b'\r\n'])
@pytest.mark.parametrize('last', [False, True])
def test_outside_addons_plugins_are_removed_and_restored_byte_exactly(eol, last):
    raw = PROJECT.read_bytes().replace(b'\r\n', b'\n')
    if last:
        raw = raw[:raw.index(b'[rendering]')]
    raw = raw.replace(b'\n', eol)
    settings = OverlaySettings.capture(raw)
    assert b'editor_plugins' not in settings.project
    assert b'voxel_atlas_refresh' not in settings.project
    assert settings.plugins in raw and settings.restore(settings.project) == raw
    output = settings.project.replace(b'MCP scene plan regression', b'Native changed setting')
    assert settings.restore(output) == raw.replace(b'MCP scene plan regression', b'Native changed setting')


@pytest.mark.parametrize('path', [
    'res://addons/example/plugin.cfg', 'res://editor/voxel_atlas_refresh/plugin.cfg',
    'res://plugin.cfg', 'res://editor/Плагин с пробелами/plugin.cfg',
])
def test_canonical_project_plugin_paths_do_not_require_an_addons_prefix(path):
    raw = ('config_version=5\n[editor_plugins]\nenabled=PackedStringArray("' + path + '")\n').encode('utf-8')
    settings = OverlaySettings.capture(raw)
    assert settings.project == b'config_version=5\n'
    assert settings.restore(settings.project) == raw


@pytest.mark.parametrize('source', [PROJECT.read_bytes(), b'config_version=5\n'])
@pytest.mark.parametrize('unexpected', [b'\n[editor_plugins]\nenabled=PackedStringArray()\n',
                                        b'\n[application]\nconfig/name="res://_t1_overlay/plugin.cfg"\n'])
def test_native_output_cannot_introduce_a_plugin_section(source, unexpected):
    settings = OverlaySettings.capture(source)
    with pytest.raises(AppError) as caught:
        settings.restore(settings.project + unexpected)
    assert caught.value.kind == 'conflict'
