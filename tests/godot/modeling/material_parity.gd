extends SceneTree

func _initialize() -> void:
	call_deferred("check_parity")

func capture(view: SubViewport, path: String) -> Image:
	for i in range(8): await process_frame
	await RenderingServer.frame_post_draw
	var image := view.get_texture().get_image()
	image.convert(Image.FORMAT_RGBA8)
	assert(image.get_size() == Vector2i(960,540))
	assert(image.save_png(path) == OK)
	return image

func check_parity() -> void:
	root.size = Vector2i(960,540)
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://fixture.json"))
	var viewport = load("res://addons/godot_agent/editor/native/modeling/viewport.gd").new()
	root.add_child(viewport)
	viewport.size = Vector2(960,540)
	await process_frame
	viewport.view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	viewport.camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	viewport.camera.keep_aspect = Camera3D.KEEP_WIDTH
	viewport.camera.size = 10
	viewport.camera.position = Vector3(0,1,10)
	viewport.camera.look_at(Vector3(0,1,0))
	viewport.camera.near = .05
	viewport.camera.far = 40
	viewport.add_meshes(data.meshes, data.materials, {})
	var exported = load("res://model.tscn").instantiate()
	var exported_materials := {}
	for mesh in exported.find_children("*","MeshInstance3D",true,false):
		exported_materials[mesh.get_parent().get_meta("gamodel_id")] = mesh.mesh.surface_get_material(0)
	var mismatches: Array = []
	# Let the rendering server upload native ImageTextures before reading them back.
	var native_image: Image = await capture(viewport.view,"res://native.png")
	for case in data.cases:
		var preview: StandardMaterial3D = viewport._nodes[case.id].material_override
		var saved: StandardMaterial3D = exported_materials[case.id]
		var expected := BaseMaterial3D.TRANSPARENCY_ALPHA if case.alpha < 1 else BaseMaterial3D.TRANSPARENCY_DISABLED
		assert(saved.transparency == expected, "Exporter policy changed: " + case.id)
		if preview.transparency != expected:
			mismatches.append({"id":case.id,"native":preview.transparency,"export":saved.transparency})
		assert(preview.albedo_color.is_equal_approx(saved.albedo_color))
		assert(is_equal_approx(preview.metallic,saved.metallic))
		assert(is_equal_approx(preview.roughness,saved.roughness))
		assert(preview.cull_mode == saved.cull_mode)
		assert(preview.depth_draw_mode == saved.depth_draw_mode)
		assert((preview.albedo_texture != null) == case.textured)
		assert((saved.albedo_texture != null) == case.textured)
		if case.textured:
			assert(preview.texture_filter == saved.texture_filter)
			assert(preview.texture_repeat == saved.texture_repeat)
			var native_texture := preview.albedo_texture.get_image()
			var saved_texture := saved.albedo_texture.get_image()
			assert(native_texture != null and saved_texture != null, "Texture readback: %s native=%s/%s export=%s/%s" % [case.id,preview.albedo_texture.get_class(),native_texture != null,saved.albedo_texture.get_class(),saved_texture != null])
			for y in range(2):
				for x in range(2):
					assert(native_texture.get_pixel(x,y).is_equal_approx(saved_texture.get_pixel(x,y)))
	viewport.clear()
	viewport.parts.add_child(exported)
	var export_image: Image = await capture(viewport.view,"res://export.png")
	var native_bytes := native_image.get_data()
	var export_bytes := export_image.get_data()
	assert(native_bytes.size() == export_bytes.size())
	var max_difference := 0
	for i in range(native_bytes.size()):
		max_difference = maxi(max_difference,absi(int(native_bytes[i])-int(export_bytes[i])))
	var report := {"mismatches":mismatches,"max_channel_difference":max_difference,"case_count":data.cases.size()}
	var file := FileAccess.open("res://comparison.json",FileAccess.WRITE)
	file.store_string(JSON.stringify(report))
	file.close()
	if not mismatches.is_empty() or max_difference > 2:
		push_error(JSON.stringify(report))
		quit(5)
		return
	print("MODELING_MATERIAL_PARITY_OK " + JSON.stringify(report))
	viewport.queue_free()
	await process_frame
	quit(0)
