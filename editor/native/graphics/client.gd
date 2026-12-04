@tool
extends "../modeling/client.gd"
## The existing bounded authenticated transport; graphics has its own native scope.
func request(args: Dictionary) -> Dictionary:
	return await post("/graphics/manual",args)

func command(action: String, extra: Dictionary = {}) -> Dictionary:
	var args := extra.duplicate(true)
	args["action"] = action
	if action not in ["new","list","generators","open","import_png"]:
		args["identity"] = identity.duplicate(true)
	if action in ["batch","undo","redo","close","reopen","publish_prepare","publish_confirm","publish_rollback"]:
		args["expected_revision"] = revision
		args["request_id"] = request_id()
	var answer := await request(args)
	if answer.get("ok",false) and action in ["new","open","import_png","batch","undo","redo","close","reopen","publish_confirm","publish_rollback"]:
		identity = answer["result"]["identity"]
		revision = int(answer["result"]["revision"])
	return answer
