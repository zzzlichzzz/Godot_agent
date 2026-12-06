extends SceneTree
## Actual modeling transport and optional real UV widgets; no editor or server EXE.
var client: Node
var inspector: Control
var samples: PackedByteArray
var failures: Array[String] = []
var busy_events: Array = []
var captured: Array = []
var pending := {}

func _initialize() -> void:
	call_deferred("run")

func check(condition: bool, message: String) -> void:
	if not condition:
		failures.append(message)
		print("CLIENT_PRECISION_FAILURE:",message)

func type_name(value: Variant) -> String:
	if value is int: return "int"
	if value is float: return "float"
	if value is String: return "string"
	return "other"

func rule(offset: int) -> Dictionary:
	return {"rotation":0,"flip_u":false,"flip_v":false,
		"tile_m":[samples.decode_double(offset),samples.decode_double(offset+8)]}

func source_faces() -> Dictionary:
	var faces := {"front/-Z":rule(0),"back/+Z":rule(16),"top/+Y":rule(32),
		"bottom/-Y":rule(48)}
	for offset in range(64,samples.size(),16):
		faces["side/%d" % ((offset-64)/16)] = rule(offset)
	return faces

func widget(name: String):
	var node = inspector.find_child(name,true,false)
	assert(node != null,"Missing actual UV widget: " + name)
	return node

func widget_operation(faces: Dictionary, scenario: String) -> Array:
	var scroll := ScrollContainer.new()
	root.add_child(scroll)
	scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	inspector = load("res://editor/native/modeling/inspector.gd").new()
	scroll.add_child(inspector)
	inspector.operations_requested.connect(func(ops): captured.append(ops.duplicate(true)))
	var material := {"id":"default","name":"Default","color":[1,1,1,1],"metallic":0,
		"roughness":1,"texture":{"path":"res://unused.png","source":null,
		"filter":"nearest","repeat":true,"uv_mode":"meter_tile","uv_faces":faces}}
	var row := {"id":"part","name":"Part","type":"box","parent":null,
		"position":[0,0,0],"basis":[1,0,0,0,1,0,0,0,1],"pivot":[0,0,0],
		"geometry":{"size":[2,1,.5]},"material":"default","visible":true,
		"locked":false,"order":0}
	inspector.display(row,{"default":material})
	for node in inspector.find_children("*","Button",true,false):
		if node.text == "Материал": node.button_pressed = true
	await process_frame
	await process_frame
	check(captured.is_empty(),"Displaying a binding must not emit a request")
	if scenario == "rotation":
		widget("UVRotation").select(1)
		widget("UVRotation").item_selected.emit(1)
	else:
		widget("UVFlipU").button_pressed = true
	widget("UVApply").pressed.emit()
	check(captured.size() == 1,"Actual UV Apply must produce exactly one batch")
	return captured[0] if captured.size() == 1 else []

func start_request(packet: Dictionary) -> void:
	pending.answer = await client.request(packet)

func run() -> void:
	create_timer(25).timeout.connect(func(): quit(98))
	var args := OS.get_cmdline_user_args()
	var scenario: String = args[0]
	# Fixed test-only credential avoids reading or creating any real project token.
	AgentServer._token_cache = "fixture-client-precision-token"
	samples = FileAccess.get_file_as_bytes("res://samples.bin")
	client = load("res://editor/native/modeling/client.gd").new()
	client.local_port = int(args[1])
	root.add_child(client)
	client.busy_changed.connect(func(value): busy_events.append(value))
	check(client._http.timeout == 30.0 and client._http.body_size_limit == 16*1024*1024,
		"Existing timeout and response bound must remain unchanged")
	var operations := [{"op":"material_uv","id":"default","uv_mode":"meter_tile",
		"faces":source_faces()}]
	if scenario in ["rotation","mirror"]:
		operations = await widget_operation(source_faces(),scenario)
	var identity := {"session_id":"precision-session","model_id":"precision-model",
		"chat_id":"manual"}
	var packet := {"action":"batch","identity":identity,"expected_revision":7,
		"request_id":"precision-request","operations":operations}
	var answer: Dictionary
	if scenario == "command":
		client.identity = identity.duplicate(true)
		client.revision = 7
		answer = await client.command("batch",{"operations":operations})
		check(client.identity == identity and client.revision == 8,
			"Existing command identity/revision completion must remain unchanged")
	elif scenario == "guards":
		var denied: Dictionary = await client.post("/modeling/manual/other",packet)
		check(not denied.ok and denied.kind == "denied" and busy_events.is_empty(),
			"Unknown routes must be refused without entering the transport")
		start_request(packet)
		check(client.busy,"First real request must own the single transport slot")
		var refused: Dictionary = await client.request(packet)
		check(not refused.ok and refused.kind == "unavailable" and client.busy,
			"Concurrent request must be refused, not queued or retried")
		while not pending.has("answer"): await process_frame
		answer = pending.answer
	else:
		answer = await client.request(packet)
	var should_succeed := scenario not in ["response_malformed","response_depth","response_long_number"]
	check(answer.get("ok",false) == should_succeed,
		"Actual HTTP response must preserve successful or malformed-response behavior")
	check(not client.busy and busy_events == [true,false],
		"Exactly one accepted request must complete and release busy")
	# Capture parsed incoming binary64, independently of JSON.stringify formatting.
	var values: Array = answer.get("result",{}).get("values",[])
	var mesh_indices: Array = []
	if scenario == "response_mesh":
		var meshes: Array = answer.get("result",{}).get("meshes",[])
		if not meshes.is_empty():
			var mesh: Dictionary = meshes[0]
			mesh_indices = mesh.get("indices",[])
			for field in ["vertices","normals","uvs"]:
				for vector in mesh.get(field,[]):
					values.append_array(vector)
	var incoming := FileAccess.open("res://incoming.bin",FileAccess.WRITE)
	for value in values: incoming.store_double(float(value))
	incoming.close()
	var result: Dictionary = answer.get("result",{})
	var semantics := {"types":values.map(type_name), "same":result.get("same"),
		"text":result.get("text"), "escaped":result.get("escaped"), "key":result.get("key"),
		"mesh_index_types":mesh_indices.map(type_name)}
	var status := FileAccess.open("res://status.json",FileAccess.WRITE)
	status.store_string(JSON.stringify({"failures":failures,"busy_events":busy_events,
		"answer_ok":answer.get("ok",false),"answer_kind":answer.get("kind",""),
		"semantics":semantics},"",true,true))
	status.close()
	# Give any accidental queued/retried request time to reach the counting endpoint.
	await create_timer(.15).timeout
	client.queue_free()
	if is_instance_valid(inspector): inspector.get_parent().queue_free()
	await process_frame
	await process_frame
	if failures.is_empty(): print("MODELING_CLIENT_PRECISION_OK:",scenario)
	quit(0 if failures.is_empty() else 1)
