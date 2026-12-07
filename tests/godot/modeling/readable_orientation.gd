extends SceneTree
## Exact outside-view F raster probes; authored mirrors must stay mirrored.
var camera: Camera3D
var ids := {}

func _initialize() -> void:
	call_deferred("run")

func collect(node: Node) -> void:
	if node.has_meta("gamodel_id"): ids[node.get_meta("gamodel_id")] = node
	for child in node.get_children(): collect(child)

func mesh_for(ident: String) -> MeshInstance3D:
	var meshes: Array = ids[ident].find_children("*","MeshInstance3D",true,false)
	assert(meshes.size()==1)
	return meshes[0]

func vector(value: Array) -> Vector3:
	return Vector3(value[0],value[1],value[2])

func verify_arrays(spec: Dictionary) -> void:
	for row in spec.elements:
		if row.type != "editable_mesh": continue
		var mesh := mesh_for(row.id)
		assert(mesh.mesh.get_surface_count()==row.mesh.surfaces.size())
		for s in mesh.mesh.get_surface_count():
			var arrays := mesh.mesh.surface_get_arrays(s)
			var wanted: Dictionary = row.mesh.surfaces[s]
			assert(arrays[Mesh.ARRAY_VERTEX].size()==wanted.vertices.size())
			assert(arrays[Mesh.ARRAY_INDEX].size()==wanted.indices.size())
			for i in wanted.indices.size(): assert(arrays[Mesh.ARRAY_INDEX][i]==int(wanted.indices[i]))
			for i in wanted.vertices.size():
				assert(arrays[Mesh.ARRAY_VERTEX][i].distance_to(vector(wanted.vertices[i]))<0.000001)
				assert(arrays[Mesh.ARRAY_NORMAL][i].distance_to(vector(wanted.normals[i]))<0.0001)
				var uv: Array = wanted.uvs[i]
				assert(arrays[Mesh.ARRAY_TEX_UV][i].distance_to(Vector2(uv[0],uv[1]))<0.000001)
			var material: StandardMaterial3D = mesh.mesh.surface_get_material(s)
			# Remove illumination from the orientation measurement only.
			material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			material.albedo_color = Color.WHITE

func expected_pixel(x: int, y: int) -> bool:
	return x<2 or y<2 or (y>=4 and y<6 and x<6)

func capture() -> Image:
	for i in 4:
		await process_frame
		await RenderingServer.frame_post_draw
	return root.get_texture().get_image()

func run() -> void:
	create_timer(60).timeout.connect(func(): quit(98))
	assert(DisplayServer.get_name()!="headless","A real renderer is required")
	root.size = Vector2i(512,512)
	var world := Node3D.new()
	root.add_child(world)
	var environment := WorldEnvironment.new()
	environment.environment = Environment.new()
	environment.environment.background_mode = Environment.BG_COLOR
	environment.environment.background_color = Color.BLACK
	world.add_child(environment)
	var model: Node3D = load("res://model.tscn").instantiate()
	world.add_child(model)
	collect(model)
	var fixture: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://fixture.json"))
	verify_arrays(fixture.spec)
	for node in ids.values():
		if node is Node3D and node!=model: node.visible = false
	camera = Camera3D.new()
	world.add_child(camera)
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = 1.5
	camera.near = 0.05
	camera.current = true
	var samples := 0
	var images := 0
	for case in fixture.cases:
		var frame: Node3D = ids[case.id]
		frame.visible = true
		var right := vector(case.frame.right)
		var up := vector(case.frame.up)
		var normal: Vector3 = (frame.global_basis*vector(case.frame.normal)).normalized()
		var centre: Vector3 = frame.to_global(right*.35+up*.5)
		camera.position = centre+normal*3
		camera.look_at(centre,(frame.global_basis*up).normalized())
		# Increasing readable-s advances both glyphs and their strokes screen-right.
		assert(camera.unproject_position(frame.to_global(right*.7)).x>camera.unproject_position(frame.to_global(Vector3.ZERO)).x)
		for mode in ["geometry","geometry_mirrored","png","png_mirrored"]:
			var ident: String = case.id+"_"+mode
			var part: Node3D = ids[ident]
			part.visible = true
			var image := await capture()
			assert(image.save_png("res://"+ident+".png")==OK)
			var mirrored: bool = mode.ends_with("_mirrored")
			var differs_from_unmirrored := 0
			for y in 10:
				for x in 7:
					var position: Vector3 = frame.to_global(right*(.05+x*.1)+up*(.95-y*.1))
					var pixel := camera.unproject_position(position)
					var color := image.get_pixel(int(pixel.x),int(pixel.y))
					var lit: bool = color.r>.5 and color.g>.5 and color.b>.5
					var expected := expected_pixel(6-x if mirrored else x,y)
					assert(lit==expected,"Wrong outside orientation: %s at %d,%d" % [ident,x,y])
					if lit!=expected_pixel(x,y): differs_from_unmirrored += 1
					samples += 1
			assert((differs_from_unmirrored>0)==mirrored)
			part.visible = false
			images += 1
		frame.visible = false
	var report := {"views":fixture.cases.size(),"images":images,"samples":samples,
		"source_arrays_preserved":true,"mirrored_controls_remained_mirrored":true}
	var output := FileAccess.open("res://orientation-result.json",FileAccess.WRITE)
	output.store_string(JSON.stringify(report))
	output.close()
	print("READABLE_ORIENTATION_OK")
	quit()
