@tool
extends EditorPlugin
## Production native animation controls -> installed HTTP -> Godot resources and rollback.

const TARGET := "res://art/animation/sonic.gaanimation.json"
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func create_timer(seconds): return get_tree().create_timer(seconds)
func quit(code = 0): get_tree().quit(code)

func _enter_tree():
	root.show()
	call_deferred("run")

func frames(count = 3):
	for index in count: await process_frame

func idle(screen):
	await process_frame
	while screen._working or screen.client.busy:
		await process_frame
	await frames()

func dialog(parent, title):
	for child in parent.get_children():
		if child is ConfirmationDialog and child.visible and child.title == title: return child
	return null

func select_frame(screen, index: int) -> void:
	screen._select_frame(index)
	screen._sync_frame_properties()
	screen._update_status()

func paint(screen, window: Window, pixel: Vector2i) -> void:
	var point: Vector2 = screen.canvas.global_position + screen.canvas.origin() + (Vector2(pixel) + Vector2(0.5, 0.5)) * screen.canvas.zoom
	var down := InputEventMouseButton.new()
	down.button_index = MOUSE_BUTTON_LEFT
	down.pressed = true
	down.position = point
	down.global_position = point
	window.push_input(down, true)
	var up := InputEventMouseButton.new()
	up.button_index = MOUSE_BUTTON_LEFT
	up.position = point
	up.global_position = point
	window.push_input(up, true)
	await idle(screen)

func run():
	create_timer(75).timeout.connect(func(): quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	var window := Window.new()
	window.title = "Animation isolated acceptance test"
	window.size = Vector2i(1440, 900)
	window.transient = true
	window.exclusive = true
	root.add_child(window)
	var host = load("res://addons/godot_agent/editor/native/workbench.gd").new()
	host.theme = EditorInterface.get_editor_theme()
	window.add_child(host)
	host.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	host.current_tab = 2
	await frames(8)
	var screen = host.animation
	screen.client.local_port = int(fixture.port)
	assert(screen.publication.automatic_enabled == false, "Animation publication must default off")
	await screen.new_animation()
	assert(not screen.client.identity.is_empty(), screen.status.text)
	assert(screen._document.width == 32 and screen._document.height == 32, screen.status.text)
	assert(screen._document.frames.size() == 1, screen.status.text)

	# Real canvas input paints the first exact RGBA frame.
	screen.canvas.fit()
	screen.canvas.ink = Color.RED
	await paint(screen, window, Vector2i(2, 3))
	assert(screen.client.revision == 1, screen.status.text)
	assert(screen.canvas._texture.get_image().get_pixel(2, 3) == Color.RED)

	# Frame timing and a second painted frame use the production timeline controls.
	screen.duration.value = 40
	await screen.set_frame_properties()
	await screen.add_frame()
	assert(screen._document.frames.size() == 2, screen.status.text)
	select_frame(screen, 1)
	screen.canvas.ink = Color.BLUE
	await paint(screen, window, Vector2i(6, 5))
	screen.duration.value = 40
	await screen.set_frame_properties()
	assert(screen._document.frames[0].duration_ms == 40 and screen._document.frames[1].duration_ms == 40)

	# Duplicate and move exercise frame identity/order, then Undo/Redo restores the move.
	await screen.duplicate_frame()
	assert(screen._document.frames.size() == 3, screen.status.text)
	var copied_name: String = screen._document.frames[1].name + " copy"
	select_frame(screen, 2)
	await screen.move_frame(-1)
	assert(screen._document.frames[1].name == copied_name, screen.status.text)
	await screen.history("undo")
	assert(screen._document.frames[2].name == copied_name, screen.status.text)
	await screen.history("redo")
	assert(screen._document.frames[1].name == copied_name, screen.status.text)

	# Onion skin is presentation-only; playback must advance by frame durations.
	screen.onion_button.set_pressed(true)
	assert(screen.canvas.onion_skin)
	select_frame(screen, 0)
	var starting_frame: int = screen.canvas.current_frame
	screen.toggle_playback()
	var playback_changed := false
	for index in 12:
		await process_frame
		if screen.canvas.current_frame != starting_frame: playback_changed = true
	assert(playback_changed, "Playback did not catch up to a timed next frame")
	screen.stop_playback()
	select_frame(screen, 0)
	screen.toggle_playback()
	screen.set_process(false)
	screen._process(0.095)
	assert(screen.canvas.current_frame == 2 and is_equal_approx(screen._elapsed, 15.0))
	screen._process(0.315)
	assert(screen.canvas.current_frame == 1 and is_equal_approx(screen._elapsed, 10.0))
	screen.stop_playback()

	# First refusal displays the complete four-file transaction and writes nothing.
	await screen.publication.prepare(TARGET)
	var preview = dialog(screen, "Полный preview файловой транзакции")
	assert(preview != null, screen.status.text)
	assert(preview.find_children("*", "TextEdit", true, false).size() == 8)
	assert(not FileAccess.file_exists(TARGET))
	preview.get_cancel_button().pressed.emit()
	await idle(screen)
	assert(not FileAccess.file_exists(TARGET), screen.status.text)

	# Explicitly enable the animation file permission and commit one immutable plan.
	screen.publication.set_automatic(true)
	await screen.publication.prepare(TARGET)
	assert(FileAccess.file_exists(TARGET), screen.status.text)
	assert(FileAccess.file_exists("res://art/animation/sonic.png"))
	assert(FileAccess.file_exists("res://art/animation/sonic.tres"))
	assert(FileAccess.file_exists("res://art/animation/sonic.tscn"))
	var source = JSON.parse_string(FileAccess.get_file_as_string(TARGET))
	assert(source.width == 32 and source.height == 32 and source.frames.size() == 3)
	var atlas := Image.new()
	assert(atlas.load("res://art/animation/sonic.png") == OK)
	assert(atlas.get_width() == 96 and atlas.get_height() == 32)
	assert(atlas.get_pixel(2, 3) == Color.RED)
	assert(atlas.get_pixel(32 + 6, 5) == Color.BLUE)

	# Godot must load the published resources with nearest filtering and exact 32x32 frames.
	var filesystem = EditorInterface.get_resource_filesystem()
	filesystem.scan()
	await frames(4)
	while filesystem.is_scanning(): await process_frame
	await frames(8)
	var sprite_frames = ResourceLoader.load("res://art/animation/sonic.tres", "SpriteFrames", ResourceLoader.CACHE_MODE_IGNORE)
	assert(sprite_frames is SpriteFrames)
	assert(sprite_frames.get_frame_count(&"default") == 3)
	for index in sprite_frames.get_frame_count(&"default"):
		var texture = sprite_frames.get_frame_texture(&"default", index)
		assert(texture.get_width() == 32 and texture.get_height() == 32)
	var packed = ResourceLoader.load("res://art/animation/sonic.tscn", "PackedScene", ResourceLoader.CACHE_MODE_IGNORE)
	assert(packed is PackedScene)
	var instance = packed.instantiate()
	assert(instance is AnimatedSprite2D)
	assert(instance.sprite_frames.get_frame_count(&"default") == 3)
	assert(instance.texture_filter == CanvasItem.TEXTURE_FILTER_NEAREST)
	assert(instance.autoplay == &"default")
	instance.free()
	var imported_before = FileAccess.get_file_as_bytes("res://art/animation/sonic.png.import")
	assert(not imported_before.is_empty())

	await RenderingServer.frame_post_draw
	assert(window.get_texture().get_image().save_png(fixture.screenshot) == OK)

	# Rollback removes only this committed bundle; no subsequent foreign edit is introduced.
	var records = await screen.client.command("publish_list")
	assert(records.get("ok", false), str(records))
	var committed := {}
	for item in records.result.items:
		if item.state == "COMMITTED": committed = item
	assert(not committed.is_empty(), str(records))
	screen.publication._confirm_rollback(committed)
	var rollback = dialog(screen, "Откат записанных файлов")
	assert(rollback != null)
	rollback.get_ok_button().pressed.emit()
	await idle(screen)
	for path in [TARGET, "res://art/animation/sonic.png", "res://art/animation/sonic.tres", "res://art/animation/sonic.tscn"]:
		assert(not FileAccess.file_exists(path), screen.status.text)
	assert(FileAccess.get_file_as_bytes("res://art/animation/sonic.png.import") == imported_before)

	window.exclusive = false
	root.show()
	window.hide()
	root.grab_focus()
	await frames(4)
	window.queue_free()
	await frames(4)
	print("ANIMATION_INSTALLED_ROUNDTRIP_OK")
	quit(0)
