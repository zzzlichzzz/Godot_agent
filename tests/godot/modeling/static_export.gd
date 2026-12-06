extends SceneTree
## Real arrays/pixels and independent lid motion for opt-in static batching.
var world: Node3D
var camera: Camera3D

func _initialize() -> void:
	call_deferred("run")

func nodes(node: Node) -> Dictionary:
	var result := {}
	if node.has_meta("gamodel_id"): result[node.get_meta("gamodel_id")] = node
	for child in node.get_children(): result.merge(nodes(child))
	return result

func mesh_count(node: Node) -> int:
	var count := 1 if node is MeshInstance3D else 0
	for child in node.get_children(): count += mesh_count(child)
	return count

func signature(node: Node) -> Array:
	var result: Array = []
	if node is MeshInstance3D:
		var transform: Transform3D = node.global_transform
		var normal_basis := transform.basis.inverse().transposed()
		for surface in node.mesh.get_surface_count():
			var arrays: Array = node.mesh.surface_get_arrays(surface)
			var material: Material = node.mesh.surface_get_material(surface)
			for index in arrays[Mesh.ARRAY_INDEX]:
				var point: Vector3 = transform * arrays[Mesh.ARRAY_VERTEX][index]
				var normal: Vector3 = (normal_basis * arrays[Mesh.ARRAY_NORMAL][index]).normalized()
				var uv: Vector2 = arrays[Mesh.ARRAY_TEX_UV][index]
				result.append("%s|%.4f,%.4f,%.4f|%.4f,%.4f,%.4f|%.4f,%.4f" % [material.resource_name,point.x+0.0,point.y+0.0,point.z+0.0,normal.x+0.0,normal.y+0.0,normal.z+0.0,uv.x+0.0,uv.y+0.0])
	for child in node.get_children(): result.append_array(signature(child))
	result.sort()
	return result

func capture(model: Node3D, angle: int, mode: String) -> Image:
	var ids := nodes(model)
	var body: Node3D = ids.get("body",ids.get("world"))
	var original := body.global_transform
	var hinge: Node3D = ids.lid
	var start := hinge.position
	hinge.rotation_degrees.x = angle
	assert(body.global_transform.is_equal_approx(original))
	assert(hinge.position.is_equal_approx(start))
	for i in 6:
		await process_frame
		await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	assert(image.save_png("res://%s-%d.png" % [mode,angle])==OK)
	return image

func run() -> void:
	root.size = Vector2i(640,480)
	world = Node3D.new()
	root.add_child(world)
	var environment := WorldEnvironment.new()
	environment.environment = Environment.new()
	environment.environment.background_mode = Environment.BG_COLOR
	environment.environment.background_color = Color(.08,.1,.15)
	environment.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.environment.ambient_light_color = Color.WHITE
	environment.environment.ambient_light_energy = .6
	world.add_child(environment)
	var light := DirectionalLight3D.new()
	light.rotation_degrees = Vector3(-45,-30,0)
	world.add_child(light)
	camera = Camera3D.new()
	camera.position = Vector3(1.8,1.5,-2.3)
	camera.near = .05
	world.add_child(camera)
	camera.look_at(Vector3(0,.5,0))
	camera.current = true
	var original: Node3D = load("res://ordinary.tscn").instantiate()
	var compiled: Node3D = load("res://merged.tscn").instantiate()
	world.add_child(original)
	world.add_child(compiled)
	assert(mesh_count(original)==7 and mesh_count(compiled)==4)
	var a := nodes(original)
	var b := nodes(compiled)
	for id in ["body" if a.has("body") else "world","lid","hidden","glass"]:
		assert(a[id].global_transform.is_equal_approx(b[id].global_transform))
	assert(a.hidden.visible == b.hidden.visible and not b.hidden.visible)
	assert(not b.has("panel") and not b.has("band"))
	var report := {"source_meshes":7,"output_meshes":4,"angles":[0,45,75],"max_channel_difference":0,"large_difference_pixels":0}
	for angle in [0,45,75]:
		original.visible = true
		compiled.visible = false
		var left := await capture(original,angle,"ordinary")
		original.visible = false
		compiled.visible = true
		var right := await capture(compiled,angle,"merged")
		assert(signature(original)==signature(compiled),"World position/normal/UV/material signatures differ at angle %d" % angle)
		var l := left.get_data()
		var r := right.get_data()
		assert(l.size()==r.size())
		var large := 0
		for pixel in range(0,l.size(),4):
			var delta := 0
			for channel in 3: delta = maxi(delta,absi(int(l[pixel+channel])-int(r[pixel+channel])))
			report.max_channel_difference = maxi(report.max_channel_difference,delta)
			if delta > 3: large += 1
		# Raster edge rounding can differ when node transforms are baked. Require
		# >=99.9% agreement and independently compare every indexed attribute above.
		assert(large <= 307,"Too many changed pixels: %d" % large)
		report.large_difference_pixels += large
	var file := FileAccess.open("res://comparison.json",FileAccess.WRITE)
	file.store_string(JSON.stringify(report))
	file.close()
	print("STATIC_EXPORT_RENDER_OK")
	quit(0)
