extends SceneTree
## Inert HTTP replies exercise the shipped native script, never a live grant.
const NativeMCP = preload("res://addons/godot_agent/editor/native/modeling/mcp.gd")
var _failed := false
var _reports: Array = []

class Client extends Node:
	var busy := false
	var identity: Dictionary = {"original":"identity"}
	var revision := 0
	var local_port := 5000
	var calls: Array = []
	var decisions: Array = []
	var errors: Array = ["conflict"]
	var after_failure: Callable
	var before_success: Callable
	var decision_error := ""
	var expires_at := 0.0
	func command(action: String,args: Dictionary = {}) -> Dictionary:
		if action == "state": return {"ok":true,"result":{"summary":{"revision":revision}}}
		calls.append({"action":action,"args":args.duplicate(true)})
		if not errors.is_empty():
			var error: String = errors.pop_front()
			if after_failure.is_valid(): after_failure.call()
			return {"ok":false,"kind":error,"message":"Synthetic native response"}
		if before_success.is_valid(): before_success.call()
		return {"ok":true,"result":{"status":"prepared","scope":{
			"context":{"identity":identity.duplicate(true)},"recipient":{"connection":"offline"},
			"connection_id":"offline","ticket_id":"new_ticket"}}}
	func request(args: Dictionary) -> Dictionary:
		decisions.append(args.duplicate(true))
		if not decision_error.is_empty(): return {"ok":false,"kind":decision_error}
		return {"ok":true,"result":{"status":"approved","expires_at":expires_at,"remaining_commands":8}}

class Consent extends RefCounted:
	var generation := 0
	var allowed := true
	func renew_mcp(identity: Dictionary,recipient: Dictionary) -> bool:
		return allowed and identity == {"original":"identity"} and recipient == {"connection":"offline"}
	func mode(identity: Dictionary,recipient: Dictionary,_lane: String,stamp: int) -> String:
		return "automatic" if stamp == generation and renew_mcp(identity,recipient) else "blocked"

class Workspace extends Control:
	var _working := false
	var _selection: Array = []
	var client: Client
	var consent: Consent
	var status := Label.new()
	func _init() -> void:
		add_child(status)
	func _answer(answer: Dictionary) -> bool:
		return answer.get("ok",false)

func _initialize() -> void:
	call_deferred("_run")

func _expect(value: bool,message: String) -> bool:
	if not value:
		_failed = true
		for child in root.get_children():
			if child.get_script() == NativeMCP: child._scope = {}
		push_error(message)
		quit(17)
	return value

func _case(name: String,errors: Array,prepares: int,decisions: int,usable: bool,drift: String = "") -> void:
	var workspace := Workspace.new()
	workspace.client = Client.new()
	workspace.client.errors = errors.duplicate()
	workspace.client.expires_at = Time.get_unix_time_from_system()+120.0
	workspace.consent = Consent.new()
	root.add_child(workspace)
	workspace.add_child(workspace.client)
	var mcp = NativeMCP.new()
	mcp.workspace = workspace
	root.add_child(mcp)
	var original_poll = mcp._poll_client
	mcp._poll_client = Client.new()
	mcp.add_child(mcp._poll_client)
	original_poll.queue_free()
	mcp._scope = {"context":{"identity":workspace.client.identity.duplicate(true)},
		"recipient":{"connection":"offline"},"connection_id":"offline","ticket_id":"old_ticket"}
	mcp._deadline = Time.get_ticks_msec()-1
	mcp._timer.wait_time = 30.0
	mcp._timer.start()
	if drift == "disabled": workspace.consent.allowed = false
	if drift == "decision_conflict": workspace.client.decision_error = "conflict"
	if drift == "expired_decision": workspace.client.expires_at = Time.get_unix_time_from_system()-5.0
	workspace.client.after_failure = func():
		match drift:
			"consent": workspace.consent.allowed = false
			"generation": workspace.consent.generation += 1
			"identity": workspace.client.identity = {"changed":"identity"}
			"port": workspace.client.local_port += 1
			"selection": workspace._selection = ["changed"]
			"revision": workspace.client.revision += 1
			"recipient": mcp._scope.recipient = {"connection":"foreign"}
			"ticket": mcp._scope.ticket_id = "changed"
			"client_busy": workspace.client.busy = true
			"workspace_busy": workspace._working = true
			"cancel": _cancel_without_transport(mcp)
			"exit_tree":
				mcp._scope = {}
				root.remove_child(mcp)
			"delayed_consent":
				get_tree_root_timer().timeout.connect(func(): workspace.consent.allowed = false)
			"delayed_identity":
				get_tree_root_timer().timeout.connect(func(): workspace.client.identity = {"changed":"identity"})
			"delayed_cancel":
				get_tree_root_timer().timeout.connect(func(): _cancel_without_transport(mcp))
	workspace.client.before_success = func():
		match drift:
			"response_identity": workspace.client.identity = {"changed":"identity"}
			"response_port": workspace.client.local_port += 1
			"response_revision": workspace.client.revision += 1
			"response_selection": workspace._selection = ["changed"]
			"response_consent": workspace.consent.allowed = false
			"response_generation": workspace.consent.generation += 1
	if drift == "fresh":
		mcp._timer.stop()
		await mcp.prepare("offline",false)
	elif drift == "no_bound_scope":
		mcp._timer.stop()
		mcp._scope = {}
		await mcp.prepare("offline",true)
	else:
		await mcp._poll()
	if not _expect(workspace.client.calls.size() == prepares,"%s: expected %d native prepare calls, got %d" % [name,prepares,workspace.client.calls.size()]): return
	if not _expect(workspace.client.decisions.size() == decisions,"%s: unexpected native decisions" % name): return
	if not _expect(mcp._timer.is_stopped() != usable,"%s: incorrect polling state" % name): return
	for request in workspace.client.calls:
		if not _expect(request.action == "mcp_prepare" and request.args.connection_id == "offline","%s: foreign action/recipient" % name): return
		if not _expect(request.args.continue_previous == (drift != "fresh"),"%s: draft continuation changed" % name): return
	if usable:
		if not _expect(absf(mcp._expires_at-workspace.client.expires_at) < 0.001,"%s: server expiry replaced" % name): return
		if not _expect(mcp.budget_status().remaining_seconds <= 120.0,"%s: deadline extended" % name): return
		if not _expect(workspace.client.decisions[0].approved == true,"%s: approval not ordinary native decision" % name): return
	_reports.append({"name":name,"prepares":prepares,"decisions":decisions,"polling":usable})
	mcp._scope = {} # Prevent a detached revoke; there is no real connection in this fixture.
	mcp.queue_free()
	workspace.queue_free()
	await process_frame

func get_tree_root_timer() -> SceneTreeTimer:
	return create_timer(0.05)

func _cancel_without_transport(mcp: Node) -> void:
	# Exercise the shipped cancellation epoch without issuing a detached HTTP revoke.
	var scope: Dictionary = mcp._scope
	mcp._scope = {}
	mcp.cancel()
	mcp._scope = scope

func _run() -> void:
	await _case("conflict recovers",["conflict"],2,1,true)
	if _failed: return
	await _case("unavailable recovers",["unavailable"],2,1,true)
	await _case("two transient errors recover",["conflict","unavailable"],3,1,true)
	await _case("persistent contention is bounded",["conflict","conflict","conflict","conflict"],3,0,false)
	for error in ["invalid_input","denied","stale_plan","not_found"]:
		await _case("no retry for "+error,[error],1,0,false)
	await _case("autoconsent off",["conflict"],0,0,false,"disabled")
	for drift in ["consent","generation","identity","port","selection","revision","recipient","ticket","client_busy","workspace_busy","delayed_consent","delayed_identity","cancel","delayed_cancel","exit_tree"]:
		await _case("abort on "+drift,["conflict"],1,0,false,drift)
		if _failed: return
	for drift in ["response_identity","response_port","response_revision","response_selection","response_consent","response_generation"]:
		await _case("discard retry response on "+drift,["conflict"],2,0,false,drift)
		if _failed: return
	await _case("fresh draft is not retried",["conflict"],1,0,false,"fresh")
	await _case("unbound continuation is not retried",["conflict"],1,0,false,"no_bound_scope")
	await _case("decision conflict never reparses or reapproves",[],1,1,false,"decision_conflict")
	await _case("replayed expired decision stays expired",[],1,1,false,"expired_decision")
	if _failed: return
	var output := FileAccess.open("res://result.json",FileAccess.WRITE)
	output.store_string(JSON.stringify({"cases":_reports.size(),"reports":_reports,"live_dispatch":false,
		"maximum_prepare_attempts":3,"limits_and_server_deadlines_unchanged":true,
		"project_sha256":FileAccess.get_sha256("res://project.godot")},"  "))
	output.close()
	print("MODELING_NATIVE_MCP_RENEWAL_OK")
	quit(0)
