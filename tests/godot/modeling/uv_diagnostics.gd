@tool
extends EditorPlugin
var screen: Control
var window: Window
var connection: Dictionary
var fixture: Dictionary
var captures := 0
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func create_timer(seconds): return get_tree().create_timer(seconds)
func quit(code = 0): get_tree().quit(code)

func _enter_tree() -> void:
	root.show()
	call_deferred("run")

func capture(name_value: String) -> void:
	for frame in 4:
		await process_frame
		await RenderingServer.frame_post_draw
	var image: Image = screen.viewport.view.get_texture().get_image()
	assert(image != null and image.get_width()>200)
	assert(image.save_png("res://"+name_value+".png")==OK)
	captures += 1

func arrays_signature() -> Dictionary:
	var result := {}
	for id in screen.viewport._nodes:
		var arrays: Array = screen.viewport._nodes[id].mesh.surface_get_arrays(0)
		result[id] = [arrays[Mesh.ARRAY_VERTEX],arrays[Mesh.ARRAY_NORMAL],arrays[Mesh.ARRAY_TEX_UV],arrays[Mesh.ARRAY_INDEX]]
	return result

func run() -> void:
	create_timer(65).timeout.connect(func(): quit(98))
	connection = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	fixture = JSON.parse_string(FileAccess.get_file_as_string("res://uv-fixture.json"))
	AgentServer._token_cache = connection.token
	window = Window.new()
	window.size = Vector2i(1440,900)
	window.transient = true
	window.exclusive = true
	root.add_child(window)
	screen = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	window.add_child(screen)
	await process_frame
	screen.port_selector.value = int(connection.port)
	# Real native path dialog and HTTP open, not a manually populated viewport.
	screen.publication.choose_open()
	var opening: ConfirmationDialog
	for child in screen.get_children():
		if child is ConfirmationDialog and child.title=="Открыть редактируемый исходник": opening=child
	assert(opening != null)
	var input: LineEdit = opening.find_children("*","LineEdit",true,false)[0]
	input.text = "res://fixture.gamodel.json"
	opening.get_ok_button().pressed.emit()
	var deadline := Time.get_ticks_msec()+20000
	while screen.viewport._nodes.size()!=int(fixture.count) or screen._working or screen.client.busy:
		assert(Time.get_ticks_msec()<deadline,screen.status.text)
		await process_frame
	await screen._viewport_selection(str(fixture.focus))
	var revision: int = screen.client.revision
	var signature := arrays_signature()
	var display: OptionButton = screen.find_child("ModelingDisplayMode",true,false)
	var legend: Label = screen.find_child("ModelingUVLegend",true,false)
	assert(display!=null and legend!=null and not legend.visible)
	display.select(2)
	display.item_selected.emit(2)
	assert(legend.visible and "8 клеток" in legend.text)
	display.select(0)
	display.item_selected.emit(0)
	assert(not legend.visible)
	for row in fixture.expected:
		var actual: Array = screen.viewport._nodes[row.id].mesh.surface_get_arrays(0)
		assert(actual[Mesh.ARRAY_TEX_UV].size()==row.uvs.size())
		for index in row.uvs.size():
			assert(actual[Mesh.ARRAY_TEX_UV][index].is_equal_approx(Vector2(row.uvs[index][0],row.uvs[index][1])))
	screen.viewport.projection("Спереди")
	assert(screen.viewport.camera.position.z<screen.viewport.target.z,"Front must agree with semantic front/-Z")
	await capture("original-front")
	for mode in ["opaque","uv_grid","materials"]:
		screen.viewport.diagnostic_mode(mode)
		assert(screen.viewport.diagnostic_mode_name==mode)
		assert(arrays_signature()==signature,"View diagnostics must not rewrite mesh or UV data")
		for id in screen.viewport._nodes:
			var node: MeshInstance3D = screen.viewport._nodes[id]
			if mode!="materials":
				assert(node.material_override != node.get_meta("modeling_material"))
				assert(node.material_override.cull_mode==BaseMaterial3D.CULL_BACK)
				assert(node.material_override.transparency==BaseMaterial3D.TRANSPARENCY_DISABLED)
			else: assert(node.material_override==node.get_meta("modeling_material"))
		await capture(mode+"-front")
		if mode=="uv_grid":
			var grid: Image = screen.viewport._diagnostics.material(mode).albedo_texture.get_image()
			assert(grid.get_pixel(58,8).r>.8 and grid.get_pixel(58,8).g<.3,"U arrow tip must point along increasing U")
			assert(grid.get_pixel(8,58).g>.8 and grid.get_pixel(8,58).r<.3,"V arrow tip must point along increasing V")
	for face in ["front/-Z","back/+Z","left/-X","right/+X","top/+Y","bottom/-Y"]:
		screen.viewport.face_view(face)
		assert(screen.viewport.camera.position.distance_to(screen.viewport.target)>.05)
	await capture("materials-bottom")
	assert(screen.client.revision==revision,"Display changes must not edit the document")
	if fixture.moving != null:
		var fixed: Array = screen.viewport._nodes["front_panel"].mesh.surface_get_arrays(0) if screen.viewport._nodes.has("front_panel") else []
		var before: Dictionary = screen._elements[str(fixture.moving)].duplicate(true)
		await screen.edit([{"op":"transform","ids":[fixture.moving],"kind":"rotate","space":"local","value":[45,0,0]}])
		screen.viewport.face_view("front/-Z")
		screen.viewport.diagnostic_mode("uv_grid")
		await capture("uv_grid-open")
		await screen.edit([{"op":"transform","ids":[fixture.moving],"kind":"rotate","space":"local","value":[-45,0,0]}])
		assert(Vector3(screen._elements[str(fixture.moving)].position[0],screen._elements[str(fixture.moving)].position[1],screen._elements[str(fixture.moving)].position[2]).is_equal_approx(Vector3(before.position[0],before.position[1],before.position[2])))
		screen.viewport.diagnostic_mode("materials")
		if not fixed.is_empty(): assert(screen.viewport._nodes["front_panel"].mesh.surface_get_arrays(0)==fixed)
		var angle := 0
		for next_angle in [0,45,98]:
			if next_angle!=angle:
				await screen.edit([{"op":"transform","ids":[fixture.moving],"kind":"rotate","space":"local","value":[next_angle-angle,0,0]}])
			angle = next_angle
			for mode in ["materials","opaque","uv_grid"]:
				screen.viewport.diagnostic_mode(mode)
				for face in ["front/-Z","back/+Z","left/-X","right/+X","top/+Y"]:
					screen.viewport.face_view(face)
					await capture(mode+"-"+str(angle)+"-"+face.get_slice("/",0))
		await screen.edit([{"op":"transform","ids":[fixture.moving],"kind":"rotate","space":"local","value":[-angle,0,0]}])
		screen.viewport.diagnostic_mode("materials")
		var restored := arrays_signature()
		for id in signature:
			assert(restored[id][3]==signature[id][3])
			for field in 3:
				for index in signature[id][field].size():
					assert(restored[id][field][index].is_equal_approx(signature[id][field][index]),"Closing the rigid hinge must restore geometry and anchored UVs")
	for frame in 4:
		await process_frame
		await RenderingServer.frame_post_draw
	assert(window.get_texture().get_image().save_png(connection.screenshot)==OK)
	var record := FileAccess.open("res://uv-native-evidence.json",FileAccess.WRITE)
	record.store_string(JSON.stringify({"captures":captures,"case":fixture.case,"meshes":screen.viewport._nodes.size(),"view_modes":["materials","opaque","uv_grid"],"source_mutated":false,"images_transmitted":false}))
	record.close()
	window.exclusive = false
	root.show()
	window.hide()
	root.grab_focus()
	for frame in 8: await process_frame
	window.queue_free()
	for frame in 8: await process_frame
	print("MODELING_UV_DIAGNOSTICS_NATIVE_OK")
	quit(0)
