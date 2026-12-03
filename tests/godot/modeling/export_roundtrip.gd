extends SceneTree
## Independent numerical oracle: no Python geometry or exporter code is imported.
var errors: Array[String] = []
var nodes := {}
var meshes := 0

func _initialize() -> void:
	call_deferred("_run")

func _check(ok: bool, message: String) -> void:
	if not ok:
		errors.append(message)

func _walk(node: Node) -> void:
	_check(node.get_script() == null, "An exported node has a script")
	if node.has_meta("gamodel_id"):
		nodes[node.get_meta("gamodel_id")] = node
	if node is MeshInstance3D:
		meshes += 1
		_check(node.mesh is ArrayMesh and node.mesh.get_surface_count() == 1, "Unexpected mesh structure")
	for child in node.get_children():
		_walk(child)

func _run() -> void:
	var scene := load("res://model.tscn") as PackedScene
	if scene == null:
		print("EXPORT_ERRORS: scene failed to load")
		quit(1)
		return
	var model := scene.instantiate()
	root.add_child(model)
	_walk(model)
	_check(meshes == 3, "Expected separate body, lid and five-sided cylinder")
	_check(nodes.size() == 5 and nodes.has("lid") and nodes.has("g"), "Stable IDs were lost")
	if nodes.has("lid") and nodes.has("body") and nodes.has("peg"):
		var lid: Node3D = nodes.lid
		var lid_mesh := lid.get_child(0) as MeshInstance3D
		var body_mesh := nodes.body.get_child(0) as MeshInstance3D
		var peg_mesh := nodes.peg.get_child(0) as MeshInstance3D
		_check(lid.get_parent() == nodes.g.get_child(0), "Group structure lost")
		_check(lid.global_position.is_equal_approx(Vector3(4.2, .7, 0)), "Lid hinge world position")
		_check(lid_mesh.to_global(Vector3(-.6, -.05, -.4)).is_equal_approx(Vector3(1.8, .7, 1.2)), "Local mesh and group affine transform")
		lid.rotation_degrees.x = 90
		_check(lid_mesh.to_global(Vector3(-.6, -.05, -.4)).is_equal_approx(Vector3(4.2, 1.5, 1.2)), "Lid cannot rotate independently about its hinge")
		_check(body_mesh.to_global(Vector3(-.6, -.3, -.4)).is_equal_approx(Vector3(1.8, .1, 1.2)), "Lid rotation moved the body")
		var box := body_mesh.mesh.surface_get_arrays(0)
		var cylinder := peg_mesh.mesh.surface_get_arrays(0)
		_check(box[Mesh.ARRAY_VERTEX].size() == 24 and box[Mesh.ARRAY_INDEX].size() == 36, "Box topology changed")
		_check(cylinder[Mesh.ARRAY_INDEX].size() == 60, "Five-sided closed cylinder topology changed")
		for normal in cylinder[Mesh.ARRAY_NORMAL]:
			_check(abs(normal.length() - 1.0) < .0001, "Cylinder normals corrupted")
		var mat := lid_mesh.mesh.surface_get_material(0) as StandardMaterial3D
		_check(mat != null and mat.albedo_color.is_equal_approx(Color(.2, .4, .6, 1)), "Material color changed")
		_check(is_equal_approx(mat.metallic, .25) and is_equal_approx(mat.roughness, .75), "PBR values changed")
	model.free()
	if errors.is_empty():
		print("MODELING_EXPORT_OK")
	else:
		print("EXPORT_ERRORS:", JSON.stringify(errors))
	quit(0 if errors.is_empty() else 1)
