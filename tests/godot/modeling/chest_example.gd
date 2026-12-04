extends SceneTree
## Ordinary game-runtime acceptance, not an EditorPlugin workspace substitute.
const BASE = "res://addons/godot_agent/examples/modeling/chest/"

func _initialize() -> void:
	call_deferred("run")

func frames(count: int = 3) -> void:
	for i in count: await process_frame

func run() -> void:
	root.size = Vector2i(960,780)
	var demo = load(BASE+"demo.tscn").instantiate(); root.add_child(demo)
	demo.automatic = false
	await frames()
	var chest = demo.get_node("Chest")
	var player: AnimationPlayer = chest.get_node("AnimationPlayer")
	var lid: Node3D = chest.get_node("Model/Lid__lid")
	var body: Node3D = chest.get_node("Model/Body__body")
	var hinge := lid.global_position; var body_transform := body.global_transform
	assert(hinge.is_equal_approx(Vector3(0,.745,.445)))
	assert(player.has_animation("open") and player.has_animation("close") and player.has_animation("RESET"))
	var meshes: Array[Node] = chest.find_children("*","MeshInstance3D",true,false)
	assert(meshes.size() == 77,str(meshes.size()))
	var textured = 0
	for mesh in meshes:
		var material = mesh.get_active_material(0)
		assert(material != null)
		if material.albedo_texture != null:
			textured += 1
			assert(material.texture_filter == BaseMaterial3D.TEXTURE_FILTER_NEAREST)
	assert(textured > 40)
	for name in ["wood","iron"]:
		var texture: Texture2D = load(BASE+"textures/"+name+".png")
		assert(texture.get_size() == Vector2(32,32))
		var image := texture.get_image(); assert(not image.is_compressed())
		assert(not image.has_mipmaps()); image.convert(Image.FORMAT_RGBA8)
		var original := Image.new()
		assert(original.load_png_from_buffer(FileAccess.get_file_as_bytes(BASE+"textures/"+name+".png")) == OK)
		original.convert(Image.FORMAT_RGBA8)
		assert(image.get_data() == original.get_data(),"Lossless texture import changed pixels")
	var event := InputEventKey.new(); event.keycode = KEY_SPACE; event.pressed = true
	Input.parse_input_event(event); await frames()
	assert(chest.opened and not demo.automatic,"Space did not toggle the delivered chest")
	player.seek(.48,true)
	assert(abs(lid.rotation_degrees.x-70) < .1)
	player.seek(.95,true); player.pause()
	assert(abs(lid.rotation_degrees.x-98) < .1)
	assert(lid.global_position.is_equal_approx(hinge) and body.global_transform.is_equal_approx(body_transform))
	assert(lid.to_global(Vector3(0,0,-.89)).y > 1.5)
	await frames(); await RenderingServer.frame_post_draw
	assert(root.get_texture().get_image().save_png("res://open.png") == OK)
	chest.set_open(false); player.advance(.9); player.pause()
	assert(abs(lid.rotation_degrees.x) < .1)
	assert(lid.global_position.is_equal_approx(hinge) and body.global_transform.is_equal_approx(body_transform))
	await frames(); await RenderingServer.frame_post_draw
	assert(root.get_texture().get_image().save_png("res://closed.png") == OK)
	var release := InputEventKey.new(); release.keycode = KEY_SPACE; release.pressed = false
	Input.parse_input_event(release); await frames()
	var resume := InputEventKey.new(); resume.keycode = KEY_A; resume.pressed = true
	Input.parse_input_event(resume); await frames()
	assert(demo.automatic)
	print("CHEST_EXAMPLE_OK: 77 meshes; exact lossless textures; hinge, open/close, Space and A")
	quit(0)
