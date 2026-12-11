"""Secondary dock pages and dialogs share the existing home/chat visual language."""
import os
import subprocess

import pytest

from .test_ui_bugs_live import _find_godot, isolated_native_project


PROBE = '''@tool
extends EditorPlugin

const NATIVE := "res://addons/godot_agent/editor/native/"
var ok := true
var choices: Array = []

func _enter_tree(): call_deferred("run")

func check(value: bool, reason: String) -> void:
    if not value:
        ok = false
        push_warning("SURFACE_CHECK: " + reason)

func settle() -> void:
    for frame in 8: await get_tree().process_frame

func capture(viewport: Viewport, label: String) -> void:
    for dialog in viewport.find_children("*", "AcceptDialog", true, false):
        if dialog.visible:
            check(dialog.size.x <= viewport.size.x and dialog.size.y <= viewport.size.y,
                label + " dialog fits viewport: " + str(dialog.get_path()) + " " + str(dialog.size))
    if OS.get_environment("CAPTURE") == "1":
        RenderingServer.force_draw(false)
        var image := viewport.get_texture().get_image()
        check(image.save_png(OS.get_environment("PREVIEW").path_join(label + ".png")) == OK, "capture " + label)

func within_width(parent: Control, width: int) -> void:
    for node in parent.find_children("*", "Control", true, false):
        if node.is_visible_in_tree():
            var rect: Rect2 = node.get_global_rect()
            check(rect.position.x >= 0 and rect.end.x <= width + 1, "overflow " + str(node.get_path()))

func dialog_surface(dialog: AcceptDialog, label: String, exclusive: bool = false) -> void:
    var surface = dialog.find_child("AgentDialogSurface", true, false)
    check(surface is PanelContainer or dialog.get_label().has_theme_stylebox_override("normal"), label + " shared surface")
    check(dialog.get_ok_button().has_theme_color_override("font_color"), label + " themed primary action")
    check(dialog.exclusive == exclusive, label + " preserves modality")
    if dialog is ConfirmationDialog:
        check(dialog.get_cancel_button().has_theme_color_override("font_color"), label + " themed cancel")

func run() -> void:
    var viewport := SubViewport.new()
    viewport.disable_3d = true
    viewport.gui_embed_subwindows = true
    viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
    add_child(viewport)
    var surface := PanelContainer.new()
    surface.theme = EditorInterface.get_editor_theme()
    surface.add_theme_stylebox_override("panel", surface.theme.get_stylebox("panel", "TabContainer"))
    viewport.add_child(surface)
    surface.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    load(NATIVE + "agent_locale.gd").set_lang(OS.get_environment("LANGUAGE"))
    var screen = load(NATIVE + "agent_start_screen.gd").new()
    surface.add_child(screen)
    screen.set_server_running(true)
    var T = screen._T()
    screen.load_chat_requested.connect(func(id): choices.append(["chat", id]))
    screen.new_chat_requested.connect(func(id): choices.append(["site", id]))
    screen.delete_chat_requested.connect(func(id): choices.append(["delete", id]))
    screen.set_chats([{"id":"c1", "title":"Проверка сцены / Scene review", "site_name":"Qwen"},
        {"id":"c2", "title":"Сохранённый чат / Saved chat", "site_name":"DeepSeek", "prompt_stale":true}])
    screen.set_sites([{"id":"qwen", "name":"Qwen"}, {"id":"deepseek", "name":"DeepSeek"}])
    screen.set_api_settings({"providers":[{"id":"demo", "name":"Demo API", "ready":true,
        "has_key":true, "model":"demo-model", "note_ru":"Демонстрационные настройки.",
        "note_en":"Demonstration settings only."}], "defaults":{"provider":"demo"},
        "dns":{"available":false}, "config_path":"/temporary-demo/settings.json"})
    for width in [T.px(250), T.px(420)]:
        viewport.size = Vector2i(width, T.px(740))
        for page in ["chats", "sites", "api"]:
            screen.call("show_" + page)
            await settle()
            within_width(screen, width)
            capture(viewport, page + "-" + str(width))
    var row = screen._chats_list.get_child(0)
    check(row is PanelContainer and row.has_theme_stylebox_override("panel"), "saved chat card")
    var site = screen._sites_list.get_child(0)
    check(site is Button and not site.flat, "site uses the home action surface")
    # Signals still route to the original IDs; rendering must not perform the action.
    check(choices.is_empty(), "no action merely from rendering")
    var chat_buttons = row.find_children("*", "Button", true, false)
    chat_buttons[0].pressed.emit()
    site.pressed.emit()
    check(choices == [["chat","c1"], ["site","qwen"]], "list actions unchanged")
    screen._request_chat_delete("c1", "Проверка сцены / Scene review")
    dialog_surface(screen._delete_dialog, "delete")
    screen._delete_dialog.get_cancel_button().pressed.emit()
    await settle()
    check(choices.size() == 2, "cancel never deletes")
    viewport.size = Vector2i(T.px(1100), T.px(850))
    screen._on_api_pick_open()
    dialog_surface(screen._api_pick_dialog, "provider picker")
    await settle()
    capture(viewport, "provider-picker")
    screen._api_pick_dialog.hide()
    screen.hide()
    viewport.size = Vector2i(T.px(1100), T.px(850))
    var panel = load(NATIVE + "agent_panel.tscn").instantiate()
    panel.set_script(load(NATIVE + "surface_probe_panel.gd"))
    surface.add_child(panel)
    panel._update_offer = load(NATIVE + "agent_update_offer.gd").new()
    panel.add_child(panel._update_offer)
    panel._updater = load(NATIVE + "agent_updater.gd").new()
    panel.add_child(panel._updater)
    panel._on_settings_pressed()
    dialog_surface(panel._settings_dialog, "settings")
    check(panel._allow_addons_check.disabled and not panel._allow_addons_check.button_pressed, "addon policy remains locked")
    check(panel._allow_self_edit_check.disabled and not panel._allow_self_edit_check.button_pressed, "self editing remains locked")
    await settle()
    check(panel._settings_dialog.size.y <= viewport.size.y, "settings fit viewport: " + str(panel._settings_dialog.size))
    capture(viewport, "settings")
    panel._settings_dialog.hide()
    panel._ensure_safe_rename_dialog()
    panel._ensure_safe_node_rename_dialog()
    for dialog in [panel._safe_rename_dialog, panel._safe_node_rename_dialog]:
        dialog_surface(dialog, "rename")
        dialog.popup_centered(Vector2i(T.px(650), T.px(340)))
        await settle()
        capture(viewport, "node-rename" if dialog == panel._safe_node_rename_dialog else "file-rename")
        dialog.get_cancel_button().pressed.emit()
    panel._open_update_dialog({"version":"0.10.1", "notes":"[b]Preview only[/b]\\nNo download or installation."})
    dialog_surface(panel._update_dialog, "update review")
    await settle()
    capture(viewport, "update-review")
    panel._update_dialog.hide()
    var updater = panel._updater
    var update_info = {"version":"0.10.3", "digest":"preview-only", "plan":{"files":[]}}
    updater._confirm_plan(update_info)
    dialog_surface(updater._confirmation, "update confirmation", true)
    await settle()
    capture(viewport, "update-confirmation")
    updater._confirmation.get_cancel_button().pressed.emit()
    await settle()
    check(updater.launched.is_empty(), "cancel never launches installer")
    updater._confirm_plan(update_info)
    updater._confirmation.get_ok_button().pressed.emit()
    await settle()
    check(updater.launched == ["apply"], "approved update reaches only recorded helper")
    for child in updater.get_children():
        if child is AcceptDialog:
            dialog_surface(child, "update waiting notice", true)
            capture(viewport, "update-waiting")
            child.hide()
    var offer = panel._update_offer
    dialog_surface(offer, "update offer")
    var browser = load(NATIVE + "agent_browser_setup.gd").new()
    panel.add_child(browser)
    dialog_surface(browser, "browser setup", true)
    check(not offer.visible and not browser.visible, "presentation does not launch setup/update")
    offer.set_release({"has_update":true, "version":"0.10.2"})
    offer.set_server_running(true)
    await settle()
    capture(viewport, "update-offer")
    offer.get_cancel_button().pressed.emit()
    offer.hide()
    browser.title = "Browser setup / Настройка браузера"
    browser.dialog_text = "Preview only / Только предпросмотр.\\nNo commands are executed."
    browser.popup_centered()
    await settle()
    capture(viewport, "browser-setup")
    browser.hide()
    panel.hide()
    viewport.size = Vector2i(T.px(420), T.px(320))
    var plan = load(NATIVE + "PlanChecklistCard.tscn").instantiate()
    surface.add_child(plan)
    plan.setup("План / Plan", ["Просмотреть / Inspect", "Изменить / Edit"])
    check(plan.get_theme_stylebox("panel").bg_color == T.panel_style("agent").bg_color, "plan shared surface")
    plan.plan_paused.connect(func(): choices.append(["pause"]))
    plan.plan_continued.connect(func(): choices.append(["continue"]))
    plan.plan_rollback_requested.connect(func(): choices.append(["rollback"]))
    plan.pause_btn.pressed.emit()
    check(plan._paused and plan.continue_btn.visible and not plan.pause_btn.visible, "pause preserved")
    plan.continue_btn.pressed.emit()
    plan.rollback_btn.pressed.emit()
    plan.update_step(0, "done")
    check(not plan._paused and plan.progress_bar.value == 1, "continue/progress preserved")
    check(choices.slice(2) == [["pause"], ["continue"], ["rollback"]], "plan signals preserved")
    await settle()
    within_width(plan, viewport.size.x)
    capture(viewport, "plan")
    print("SECONDARY_SURFACES_OK" if ok else "SECONDARY_SURFACES_FAILED")
    get_tree().quit(0 if ok else 2)
'''


@pytest.mark.needs_live
@pytest.mark.parametrize('palette,language,scale', [('dark', 'ru', 2), ('light', 'en', 3)])
def test_secondary_surfaces(palette, language, scale, isolated_native_project, tmp_path):
    godot = _find_godot()
    if not godot:
        pytest.skip('Godot 4.6 binary not installed')
    project, env, _ = isolated_native_project
    settings = project / 'project.godot'
    settings.write_text('config_version=5\n', 'utf-8')
    native = project / 'addons/godot_agent/editor/native'
    # Keep the real panel, controls and handlers. Isolate only transport and lifecycle.
    (native / 'surface_probe_panel.gd').write_text('''@tool
extends "agent_panel.gd"
func _ready() -> void: pass
func _exit_tree() -> void: pass
func _request_chats(_kind: String, _extra: Dictionary, _allow_autostart: bool = true) -> void: pass
''', 'utf-8')
    updater = native / 'agent_updater.gd'
    updater.rename(native / 'surface_updater_base.gd')
    updater.write_text('''@tool
extends "surface_updater_base.gd"
var launched: Array = []
func _launch(phase: String, _force_check: bool) -> void: launched.append(phase)
func shutdown_server() -> bool: return true
''', 'utf-8')
    check = project / 'addons/check'
    check.mkdir()
    (check / 'plugin.cfg').write_text('[plugin]\nname="Surfaces"\nscript="check.gd"\n', 'utf-8')
    (check / 'check.gd').write_text(PROBE, 'utf-8')
    preset = 'Light' if palette == 'light' else 'Default'
    profile = ('[gd_resource type="EditorSettings" format=3]\n\n[resource]\n'
               f'interface/theme/color_preset = "{preset}"\n'
               f'interface/theme/follow_system_theme = false\ninterface/editor/display_scale = {scale}\n')
    for folder in [tmp_path / 'appdata/Godot', tmp_path / 'config/godot']:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'editor_settings-4.6.tres').write_text(profile, 'utf-8')
    subprocess.run([godot, '--headless', '--import', '--path', str(project)], env=env,
                   capture_output=True, check=True, timeout=75)
    settings.write_text('config_version=5\n[editor_plugins]\n'
                        'enabled=PackedStringArray("res://addons/check/plugin.cfg")\n', 'utf-8')
    capture = os.environ.get('GODOT_AGENT_DOCK_CAPTURE') == '1'
    flags = ['--rendering-method', 'gl_compatibility'] if capture else ['--headless']
    proc = subprocess.run([godot, *flags, '--editor', '--path', str(project), '--quit-after', '1800'],
                          env=dict(env, PALETTE=palette, LANGUAGE=language, PREVIEW=str(tmp_path), CAPTURE=str(int(capture))),
                          capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=75)
    log = proc.stdout + proc.stderr
    (tmp_path / 'surfaces.log').write_text(log, 'utf-8')
    assert proc.returncode == 0 and 'SECONDARY_SURFACES_OK' in log and 'SCRIPT ERROR' not in log, log
