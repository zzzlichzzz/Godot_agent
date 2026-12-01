"""Measure the complete production composer hint, not an abbreviated test label."""
import os

import pytest

from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


PROBE = '''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 10000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.05).timeout
    return check.call()
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return p._link and p._start_screen and not p._link.is_inflight() and not p._is_network_busy):
        get_tree().quit(2); return
    var viewport := SubViewport.new()
    viewport.disable_3d = true
    viewport.size = Vector2i(250, 640)
    viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
    add_child(viewport)
    var surface := PanelContainer.new()
    surface.theme = EditorInterface.get_editor_theme()
    surface.add_theme_stylebox_override("panel", surface.theme.get_stylebox("panel", "TabContainer"))
    viewport.add_child(surface)
    surface.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    var layout := VBoxContainer.new()
    surface.add_child(layout)
    # Reuse the production field and button, including their signals and styling.
    var composer: BoxContainer = p.input_field.get_parent()
    composer.reparent(layout)
    var field: TextEdit = p.input_field
    var locale = load("res://addons/godot_agent/editor/native/agent_locale.gd")
    var ok := true
    for mode in ["browser", "api"]:
        p._on_chats_payload("new", {"current_id": "hint-" + mode, "kind": mode,
            "site_id": "qwen", "site": "Fixture", "model": "Fixture"}, {})
        if p._pagewait_timer: p._pagewait_timer.stop()
        p._live_timer.stop()
        p._set_ui_busy(false)
        for lang in ["ru", "en"]:
            locale.set_lang(lang)
            p._on_language_changed()
            for width in [250, 420, 250]:
                viewport.size.x = width
                for i in 8: await get_tree().process_frame
                var hint := field.placeholder_text
                ok = ok and hint == p._t("input_placeholder") and "Shift+Enter" in hint
                # Let TextEdit itself shape the identical text, independently of
                # the production sizing calculation. All wrapped lines must fit.
                field.text = hint
                for i in 3: await get_tree().process_frame
                var normal: StyleBox = field.get_theme_stylebox("normal")
                var needed := field.get_total_visible_line_count() * field.get_line_height()
                var available := field.size.y - normal.get_minimum_size().y
                var fits: bool = needed <= available + 1 and field.get_global_rect().end.x <= width + 1
                fits = fits and composer.size.y < viewport.size.y * 0.65
                if width == 250: fits = fits and field.size.x >= width * 0.8
                print("INPUT_HINT ", mode, " ", lang, " width=", width, " height=", field.size.y,
                    " field_width=", field.size.x, " font_size=", field.get_theme_font_size("font_size"),
                    " needed=", needed, " available=", available, " fits=", fits)
                ok = fits and ok
                field.clear()
                for i in 3: await get_tree().process_frame
                if CAPTURE_ENABLED:
                    RenderingServer.force_draw(false)
                    viewport.get_texture().get_image().save_png("CAPTURE_DIR/%s-%s-%d.png" % [mode, lang, width])
                field.text = "Draft\\nUnicode: Привет 😀"
                var retained := field.text
                var history_count: int = p._view._chat_container.get_child_count()
                viewport.size.x = 420 if width == 250 else 250
                for i in 5: await get_tree().process_frame
                ok = ok and field.text == retained and p._view._chat_container.get_child_count() == history_count
                field.clear()
    print("INPUT_HINT_OK" if ok else "INPUT_HINT_CLIPPED")
    get_tree().quit(0 if ok else 3)
'''


@pytest.mark.needs_live
@pytest.mark.parametrize('palette,font_size', [('dark', 14), ('light', 20)])
def test_complete_hint_fits_both_chat_modes(palette, font_size, dock_http,
                                          isolated_native_project, tmp_path):
    _, _, _, _, run = dock_http
    _, env, _ = isolated_native_project
    from pathlib import Path

    profile = Path(env['APPDATA']) / 'Godot' if os.name == 'nt' else Path(env['XDG_CONFIG_HOME']) / 'godot'
    profile.mkdir(parents=True, exist_ok=True)
    (profile / 'editor_settings-4.6.tres').write_text(
        '[gd_resource type="EditorSettings" format=3]\n\n[resource]\n'
        f'interface/theme/color_preset = "{"Light" if palette == "light" else "Default"}"\n'
        'interface/theme/follow_system_theme = false\n'
        f'interface/editor/main_font_size = {font_size}\n', 'utf-8')
    capture = os.environ.get('GODOT_AGENT_DOCK_CAPTURE') == '1'
    run(PROBE.replace('CAPTURE_ENABLED', str(capture).lower())
        .replace('CAPTURE_DIR', tmp_path.as_posix()), capture=capture)
