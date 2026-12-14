"""Exercise the actual editor dock, including first-load UID resolution and resize feedback."""
import pytest

from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


DOCK_START = '''@tool
extends EditorPlugin

const NATIVE := "res://addons/godot_agent/editor/native/"
var failures := {}

func _enter_tree(): call_deferred("run")

func check(ok: bool, context: String):
    if not ok: failures[context] = true

func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    for i in 300:
        if p._link and not p._link.is_inflight() and not p._is_network_busy and not EditorInterface.get_resource_filesystem().is_scanning(): break
        await get_tree().create_timer(0.02).timeout
    var vbox: VBoxContainer = p.get_node("VBoxContainer")
    load(NATIVE + "agent_locale.gd").set_lang("ru")
    p._on_language_changed()
'''


PROBE = DOCK_START + '''
    var title := "Длинное название тестового диалога ".repeat(4)
    p._on_chats_payload("new", {"current_id":"1", "kind":"browser", "site_id":"arena_direct", "site":"Arena AI Direct",
        "chats":[{"id":"1","title":title,"site_name":"Arena AI Direct"}]}, {})
    if p._pagewait_timer: p._pagewait_timer.stop()
    p._live_timer.stop()
    p._set_ui_busy(false)
    var view = p._view
    # Simulate the early editor scan deterministically, only in this process's UID table.
    var ids := {}
    for name in ["UserMessageCard", "AgentMessageCard", "PlanChecklistCard", "PlanStepItem", "ToolCallCard", "DiffPreviewCard", "AgentStatusBar"]:
        var path: String = NATIVE + name + ".gd"
        var uid := ResourceUID.text_to_id(FileAccess.get_file_as_string(path + ".uid").strip_edges())
        ids[uid] = path
        if ResourceUID.has_id(uid): ResourceUID.remove_id(uid)
        check(not ResourceUID.has_id(uid) and ResourceLoader.get_resource_uid(path) == uid, "precondition: " + path)
    var loader = load(NATIVE + "agent_card_scene.gd")
    check(loader.load_scene(view.get_script(), "AgentStatusBar.tscn") != null, "status bar missing")
    view.add_user_message(title.repeat(2))
    var user = view._chat_container.get_child(-1)
    view.add_agent_message(title.repeat(12), "entry")
    var agent = view._chat_container.get_child(-1)
    agent.add_tool_call("read", {"path":"res://scripts/demo.gd"})
    view.add_plan_checklist(title, [title])
    view.add_diff_preview("res://scripts/demo.gd", "extends Node")
    view.add_confirmation_card(title, Callable(), Callable())
    view.add_question_card("key", title, title, "Применить", "Отклонить", Callable(), Callable())
    for uid in ids:
        check(ResourceUID.has_id(uid) and ResourceUID.get_id_path(uid) == ids[uid], "unregistered: " + ids[uid])
    var taken := ResourceLoader.get_resource_uid(NATIVE + "UserMessageCard.gd")
    var other := get_script().resource_path as String
    ResourceUID.set_id(taken, other)
    check(loader.load_scene(view.get_script(), "UserMessageCard.tscn") == null, "foreign UID accepted")
    check(ResourceUID.get_id_path(taken) == other, "foreign UID overwritten")
    ResourceUID.set_id(taken, ids[taken])
    var viewport := SubViewport.new()
    viewport.disable_3d = true
    viewport.size = Vector2i(747, 880)
    add_child(viewport)
    var host := Control.new()
    host.theme = EditorInterface.get_editor_theme()
    viewport.add_child(host)
    host.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    vbox.reparent(host, false)
    vbox.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    for width in [747, 270, 250, 420, 1000, 270]:
        viewport.size.x = width
        if width == 250:
            p._bar_btn_reload.show()
            p._update_badge.text = "0.12.0"
            p._update_badge.show()
            p._on_chat_rename_pressed()
        for i in 12: await get_tree().process_frame
        var tag := str(width) + ": "
        check(vbox.is_visible_in_tree() and vbox.size.x <= width, tag + "dock " + str(vbox.size))
        check(not view._scroll.get_h_scroll_bar().visible, tag + "horizontal scrollbar")
        check(user.content.get_line_count() > 1 and agent.content.get_line_count() > 1, tag + "wrapping")
        check(p._chat_select.get_selected_metadata() == "1" and p._chat_select.get_item_text(0).begins_with(title), tag + "title")
        for control in [p.input_field, p.send_button, p._bar_btn_settings, p._bar_btn_home, user.copy_btn, agent.copy_btn,
                        agent.rollback_btn, agent.expand_btn, p._rename_edit if width == 250 else p._chat_select]:
            check(is_instance_valid(control) and control.is_visible_in_tree() and control.size.x > 0, tag + str(control))
        for child in vbox.find_children("*", "Control", true, false):
            if child.is_visible_in_tree() and child.get_viewport() == viewport:
                var rect: Rect2 = child.get_global_rect()
                check(rect.position.x >= -1 and rect.end.x <= width+1, tag + str(vbox.get_path_to(child)) + str(rect))
        if width == 250: p._cancel_chat_rename()
    vbox.reparent(p, false)
    print("DOCK_RESIZE ", failures.keys().slice(0, 12))
    get_tree().quit()
'''


@pytest.mark.needs_live
def test_chat_dock_early_card_uids_and_resize(dock_http):
    _, project, _, _, run_probe = dock_http
    native = project / 'addons/godot_agent/editor/native'
    sidecars = {p: p.read_bytes() for p in native.glob('*.gd.uid')}
    run_probe(PROBE)
    log = (project.parent / 'dock-probe.log').read_text('utf-8')
    assert 'DOCK_RESIZE []' in log and 'invalid UID' not in log and 'ERROR:' not in log, log
    assert {p: p.read_bytes() for p in native.glob('*.gd.uid')} == sidecars


EDITOR_DOCK = DOCK_START + '''
    get_window().mode = Window.MODE_WINDOWED
    get_window().size = Vector2i(1510, 994)
    for i in 30: await get_tree().process_frame
    # Keep the EditorDock wrapper and its real tab and split containers.
    var child: Node = p
    var split: SplitContainer
    while child.get_parent():
        var parent := child.get_parent()
        if parent is TabContainer:
            parent.current_tab = parent.get_tab_idx_from_control(child)
        if parent is SplitContainer and parent.name == "DockHSplitMain": split = parent
        child = parent
    if not split:
        get_tree().quit(2); return
    var long_title := "Очень длинное название другого чата ".repeat(4)
    var site := "Arena AI Direct"
    var chats := [{"id":"1", "title":"New chat", "site_name":site},
                  {"id":"2", "title":long_title, "site_name":site}]
    p._pending_view = "sites"
    p._on_chats_payload("list", {"chats":chats}, {})
    p._on_chats_payload("sites", {"sites":[{"id":"arena_direct", "name":site}]}, {})
    for i in 12: await get_tree().process_frame
    p._on_chats_payload("new", {"current_id":"1", "kind":"browser", "site_id":"arena_direct", "site":site, "chats":chats}, {})
    p._on_browser_status({"ready":true})
    if p._pagewait_timer: p._pagewait_timer.stop()
    p._live_timer.stop()
    p._set_ui_busy(false)
    var hint: Label
    for label in p._view._chat_container.find_children("*", "Label", true, false):
        if label.text == p._t("pick_model_hint"): hint = label
    var widths := []
    for offset in [null, -574, -245, -574, -245]:
        if offset != null:
            var offsets := split.get_split_offsets()
            offsets[-1] = offset
            split.set_split_offsets(offsets)
        for i in 12: await get_tree().process_frame
        var dock: Rect2 = p.get_global_rect()
        widths.append(dock.size.x)
        var tag := str(dock) + ": "
        check(get_viewport().get_visible_rect().encloses(dock), tag + "window")
        check(p._chat_select.get_selected_metadata() == "1" and p._chat_select.get_item_text(1).begins_with(long_title), tag + "titles")
        check(hint != null and hint.get_line_count() > 1 and hint.get_visible_line_count() == hint.get_line_count(), tag + "hint wrapping")
        check(not p._view._scroll.get_h_scroll_bar().visible, tag + "horizontal scrollbar")
        for control in [vbox, p._chat_select, p._bar_btn_new, p._bar_btn_ren, p._bar_btn_del, p._bar_btn_home,
                        p._bar_btn_reload, p._bar_btn_settings, p._view._scroll, hint, p.input_field, p.send_button]:
            check(is_instance_valid(control) and control.is_visible_in_tree() and control.get_global_rect().has_area()
                and dock.grow(1).encloses(control.get_global_rect()), tag + str(control))
    check(widths[1] > widths[2] and widths[2] < widths[3] and widths[3] > widths[4], "resize " + str(widths))
    print("EDITOR_DOCK ", failures.keys(), " widths=", widths)
    get_tree().quit()
'''


@pytest.mark.needs_live
def test_browser_chat_in_right_editor_dock(dock_http):
    _, project, _, _, run_probe = dock_http
    run_probe(EDITOR_DOCK)
    log = (project.parent / 'dock-probe.log').read_text('utf-8')
    assert 'EDITOR_DOCK []' in log, log
    assert not any(s in log for s in ('invalid UID', 'Missing .uid', 'ERROR:')), log
