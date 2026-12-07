extends SceneTree
## Owned clean-project probe; never opens the user's game or sends AI requests.
var viewer: Node3D
var samples := 0

func _initialize() -> void:
	_run.call_deferred()

func _restored() -> void:
	for part: Node3D in viewer.rest_transforms:
		assert(part.transform.is_equal_approx(viewer.rest_transforms[part]))

func _run() -> void:
	var fixture: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://fixture.json"))
	var packed: PackedScene = load(fixture.path)
	assert(packed != null)
	viewer = packed.instantiate()
	root.size = Vector2i(1100, 800)
	root.add_child(viewer)
	await process_frame
	assert(viewer.model_label == 'Viewer "quote" \\ [node type="Node"]')
	assert(viewer.model.find_children("*", "MeshInstance3D", true, false).size() == 3)
	assert(viewer.clip_names.size() == (2 if fixture.animated else 0))
	assert(viewer.camera.current and viewer.camera.near > 0 and viewer.camera.far > viewer.distance)
	var home: Transform3D = viewer.camera.global_transform
	var move := InputEventMouseMotion.new()
	move.button_mask = MOUSE_BUTTON_MASK_LEFT
	move.relative = Vector2(80, 20)
	viewer._unhandled_input(move)
	assert(not viewer.camera.global_transform.is_equal_approx(home))
	var wheel := InputEventMouseButton.new()
	wheel.pressed = true
	wheel.button_index = MOUSE_BUTTON_WHEEL_UP
	var old_distance: float = viewer.distance
	viewer._unhandled_input(wheel)
	assert(viewer.distance < old_distance)
	move.button_mask = MOUSE_BUTTON_MASK_MIDDLE
	var old_target: Vector3 = viewer.target
	viewer._unhandled_input(move)
	assert(not viewer.target.is_equal_approx(old_target))
	for angle in [0.0, PI * 0.5, PI, -PI * 0.5]:
		viewer._view(angle, 0.12)
		assert(is_equal_approx(viewer.yaw, angle))
	viewer.rotation_button.button_pressed = true
	var old_yaw: float = viewer.yaw
	viewer._process(0.2)
	assert(viewer.yaw != old_yaw)
	viewer.rotation_button.button_pressed = false
	viewer.reset_view()
	assert(viewer.camera.global_transform.is_equal_approx(home))
	for index in viewer.clip_names.size():
		viewer.clip_picker.select(index)
		viewer._play_selected()
		_restored()
		viewer.player.advance(0.1)
		var changed := 0
		for part: Node3D in viewer.rest_transforms:
			if not part.transform.is_equal_approx(viewer.rest_transforms[part]):
				changed += 1
		assert(changed == 1)
		samples += 1
		# Switching an active clip restores every captured rest transform first.
		viewer.clip_picker.select((index + 1) % viewer.clip_names.size())
		viewer._play_selected()
		_restored()
		viewer._stop_animation()
		_restored()
	viewer._stop_animation()
	_restored()
	var key := InputEventKey.new()
	key.pressed = true
	key.physical_keycode = KEY_H
	viewer._unhandled_input(key)
	assert(not viewer.help_panel.visible)
	viewer._unhandled_input(key)
	assert(viewer.help_panel.visible)
	var rendered_pixels := 0
	if DisplayServer.get_name() != "headless":
		await process_frame
		await RenderingServer.frame_post_draw
		var image := root.get_texture().get_image()
		assert(image.save_png("res://preview-tested.png") == OK)
		# The lower view must contain rendered geometry, not merely the UI panel.
		var background := image.get_pixel(image.get_width() - 10, image.get_height() - 10)
		for y in range(300, image.get_height() - 20, 4):
			for x in range(150, image.get_width() - 150, 4):
				var color := image.get_pixel(x, y)
				if Vector3(color.r, color.g, color.b).distance_to(Vector3(background.r, background.g, background.b)) > 0.08:
					rendered_pixels += 1
		assert(rendered_pixels > 100)
	var report := FileAccess.open("res://preview-result.json", FileAccess.WRITE)
	report.store_string(JSON.stringify({"clips": viewer.clip_names.size(), "samples": samples,
		"pose_reset": true, "camera_controls": true, "rendered_model_pixels": rendered_pixels}))
	report.close()
	viewer.queue_free()
	await process_frame
	print("MODEL_PREVIEW_RUNTIME_OK")
	quit()
