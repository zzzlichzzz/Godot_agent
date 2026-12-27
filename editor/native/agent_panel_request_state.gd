@tool
extends RefCounted

## Keep the pending response kind and busy UI transition in one small owner.
static func begin(panel, kind: String) -> void:
	panel._pending_request_kind = kind
	panel._set_ui_busy(true)


static func finish(panel) -> String:
	panel._set_ui_busy(false)
	return panel._pending_request_kind
