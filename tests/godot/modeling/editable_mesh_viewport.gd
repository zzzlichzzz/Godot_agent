extends SceneTree
var viewport: Control

func _initialize() -> void:
	call_deferred("run")

func check(value: bool, message: String) -> bool:
	if not value:
		printerr("EDITABLE_MESH_FAILURE: " + message)
		quit(2)
	return value

func run() -> void:
	create_timer(15).timeout.connect(func(): quit(98))
	var fixture: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://fixture.json"))
	viewport = load("res://addons/godot_agent/editor/native/modeling/viewport.gd").new()
	root.add_child(viewport)
	viewport.size = Vector2(800,600)
	await process_frame
	viewport.add_meshes(fixture.rows,fixture.materials,{})
	var node: MeshInstance3D = viewport._nodes.editable
	if fixture.case == "surfaces":
		if not check(node.mesh.get_surface_count()==2,"Editable face materials collapsed into one surface"): return
		if not check(node.material_override==null,"Whole-element material masks authored face materials"): return
		var originals: Array = []
		for i in 2:
			var material: StandardMaterial3D = node.mesh.surface_get_material(i)
			var source: Dictionary = fixture.materials[fixture.rows[0].surfaces[i].material]
			if not check(material.albedo_color.is_equal_approx(Color(source.color[0],source.color[1],source.color[2],source.color[3])),"Wrong material on editable surface"): return
			originals.append(material)
		for mode in ["uv_grid","opaque","materials"]:
			viewport.diagnostic_mode(mode)
			if not check(node.mesh.get_surface_count()==2,"Diagnostic mode rewrote source surfaces"): return
			for i in 2:
				if not check(node.mesh.surface_get_material(i)==originals[i],"Diagnostic mode replaced authored material"): return
		if not check(node.material_override==null,"Materials mode failed to restore per-surface display"): return
	else:
		if not check(viewport.has_method("selection_from_hit"),"Viewport has no stable face/corner picking path"): return
		await physics_frame
		await physics_frame
		for probe in fixture.probes:
			var p := Vector3(probe.point[0],probe.point[1],probe.point[2])
			var hit: Dictionary = viewport.view.find_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(p,p-Vector3.UP*3))
			if not check(not hit.is_empty(),"Ray missed authored editable face"): return
			var selected: Dictionary = viewport.selection_from_hit(hit)
			if not check(selected.get("element_id")=="editable" and selected.get("face_id")==probe.face,"Physics triangle selected wrong stable source face"): return
			var expected: Dictionary = fixture.rows[0].provenance[int(hit.face_index)]
			if not check(selected.corner_ids==expected.corner_ids,"Picked triangle corner order differs from rendered provenance"): return
		var invalid := {"collider":node.get_child(0),"face_index":-1}
		if not check(viewport.selection_from_hit(invalid).is_empty(),"Negative physics index guessed a source face"): return
		invalid.face_index = 100000
		if not check(viewport.selection_from_hit(invalid).is_empty(),"Out-of-range physics index guessed a source face"): return
		var body: StaticBody3D = node.get_child(0)
		var foreign := StaticBody3D.new()
		foreign.set_meta("modeling_id","editable")
		foreign.set_meta("modeling_face_provenance",fixture.rows[0].provenance)
		node.add_child(foreign)
		if not check(viewport.selection_from_hit({"collider":foreign,"face_index":0}).is_empty(),"Foreign collider was trusted from metadata alone"): return
		body.set_meta("modeling_face_provenance",[{}])
		if not check(viewport.selection_from_hit({"collider":body,"face_index":0}).is_empty(),"Malformed face provenance was accepted"): return
		body.set_meta("modeling_face_provenance",fixture.rows[0].provenance)
	print("EDITABLE_MESH_VIEWPORT_OK")
	viewport.free()
	quit()
