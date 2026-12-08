@tool
extends "../modeling/client.gd"
## Separate authenticated transport for animation sessions.

func _init() -> void:
	project_header_name = "X-Graphics-Project"

func request(args: Dictionary) -> Dictionary:
	return await post("/graphics/animation", args)

func command(action: String, extra: Dictionary = {}) -> Dictionary:
	var args := extra.duplicate(true)
	args["action"] = action
	if action not in ["new", "list", "mcp_list"]:
		args["identity"] = identity.duplicate(true)
	if action in ["batch", "undo", "redo", "close", "reopen", "bind_chat",
		"mcp_prepare", "publish_prepare", "publish_confirm", "publish_rollback"]:
		args["expected_revision"] = revision
		args["request_id"] = request_id()
	var answer := await request(args)
	if answer.get("ok", false):
		var result: Dictionary = answer["result"]
		if result.has("identity") and result.has("revision"):
			identity = result["identity"]
			revision = int(result["revision"])
	return answer
