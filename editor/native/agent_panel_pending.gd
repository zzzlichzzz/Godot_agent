@tool
extends RefCounted

## One offer per dock. A receipt may still need its paths after the choice
## has been consumed. Editor result envelopes have a separate lifetime.
var ticket: RefCounted
var _chat := ""
var _navigation := 0
var action := ""
var path := ""
var dest := ""
var paths := PackedStringArray()
var usages: Array = []
var excluded: Dictionary = {}
var log_send := false


func offer(panel, description: String, pending := {}, reply := {}, send_log := false) -> void:
	clear(panel)
	ticket = RefCounted.new()
	_chat = panel._current_chat_id
	_navigation = panel._chat_navigation_generation
	log_send = send_log
	var identity = reply.get("preview")
	if identity is Dictionary and identity.has("digest") and identity.has("plan_id"):
		panel.set_meta("confirm_identity", {"plan_id": identity.plan_id, "digest": identity.digest, "chat_id": _chat})
	action = str(pending.get("action", ""))
	path = str(pending.get("path", ""))
	if path.is_empty(): path = str(pending.get("scene", ""))
	dest = str(pending.get("dest", ""))
	var targets = pending.get("paths")
	if not targets is Array or targets.is_empty(): targets = pending.get("affected_paths")
	if targets is Array:
		for target in targets: paths.append(str(target))
	var places = reply.get("pending_action_usages", reply.get("suggested_usages"))
	if places is Array: usages = places
	if panel.action_label: panel.action_label.text = description
	if panel.pending_action_box: panel.pending_action_box.visible = false
	panel._guard_confirm_buttons()


func current(panel, owner) -> bool:
	return ticket != null and ticket == owner and _chat == panel._current_chat_id and _navigation == panel._chat_navigation_generation


func decide(panel, owner, approved: bool) -> bool:
	if not current(panel, owner): return false
	panel._send_confirm_request(approved)
	if not current(panel, owner): return true
	# A local refusal must leave a manual choice, including in auto mode.
	if panel._view.is_auto_approve():
		panel._view.set_auto_approve(false)
		show_choice(panel, panel.action_label.text)
	return false


func show_choice(panel, description: String) -> void:
	var card = panel._view.add_confirmation_card(description,
		decide.bind(panel, ticket, true), decide.bind(panel, ticket, false))
	panel._attach_rename_usage_checklist(card)


func body(panel, approved: bool) -> Dictionary:
	var result := {"approved": approved}
	if panel.has_meta("confirm_identity"): result.merge(panel.get_meta("confirm_identity"))
	if approved and action == "rename_symbol" and not excluded.is_empty():
		result["exclude"] = excluded.keys()
	if approved:
		match action:
			"edit_scene", "create_scene":
				result["editor_semantic_hash"] = panel._pending_scene_semantic_hash
			"edit_project_settings":
				result["editor_semantic_hash"] = panel._pending_project_settings_semantic_hash
			"edit_resource":
				result["editor_semantic_hash"] = panel._pending_resource_semantic_hash
				result["dependency_fingerprint"] = panel._pending_resource_dependency_fingerprint
	return result


func consume(panel) -> void:
	ticket = null
	if panel.has_meta("confirm_identity"): panel.remove_meta("confirm_identity")
	log_send = false
	usages = []
	excluded = {}


func clear(panel) -> void:
	consume(panel)
	action = ""
	path = ""
	dest = ""
	paths = PackedStringArray()
	for kind in ["scene", "project_settings", "resource"]:
		if panel._finalize_body(kind).is_empty(): clear_preparation(panel, kind)


func clear_preparation(panel, kind: String) -> void:
	match kind:
		"scene":
			panel._pending_scene_action = {}
			panel._pending_scene_expected_hash = ""
			panel._pending_scene_semantic_hash = ""
		"project_settings":
			panel._pending_project_settings_action = {}
			panel._pending_project_settings_expected_hash = ""
			panel._pending_project_settings_semantic_hash = ""
		"resource":
			panel._pending_resource_action = {}
			panel._pending_resource_expected_hash = ""
			panel._pending_resource_semantic_hash = ""
			panel._pending_resource_dependency_fingerprint = ""
