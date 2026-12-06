@tool
extends SubViewportContainer
signal selected(id: String)
signal component_selected(id: String, face_id: String, corner_ids: Array)
signal transformed(kind: String, axis: int, amount: float)
var view: SubViewport
var camera: Camera3D
var parts: Node3D
var gizmo: Control
var target := Vector3.ZERO
var distance := 4.0
var yaw := .7
var pitch := -.45
var _nodes: Dictionary = {}
var _bodies: Dictionary = {}
var _selected_ids: Array = []
var _originals: Dictionary = {}
var _preview_pivot := Vector3.ZERO
var _projection := "Перспектива"
var diagnostic_mode_name := "materials"
var _selection_bounds: Dictionary = {}
var _diagnostics := preload("diagnostics_view.gd").new()

func _ready() -> void:
	stretch = true
	_limit_resolution()
	resized.connect(_limit_resolution)
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	custom_minimum_size = Vector2(240,240)
	focus_mode = Control.FOCUS_ALL
	view = SubViewport.new()
	view.own_world_3d = true
	view.render_target_update_mode = SubViewport.UPDATE_WHEN_VISIBLE
	add_child(view)
	parts = Node3D.new()
	view.add_child(parts)
	camera = Camera3D.new()
	view.add_child(camera)
	camera.current = true
	var environment := WorldEnvironment.new()
	environment.environment = Environment.new()
	environment.environment.background_mode = Environment.BG_COLOR
	environment.environment.background_color = Color(.09,.11,.14)
	environment.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.environment.ambient_light_color = Color(.65,.7,.8)
	environment.environment.ambient_light_energy = .7
	view.add_child(environment)
	var light := DirectionalLight3D.new()
	light.rotation_degrees = Vector3(-50,-30,0)
	view.add_child(light)
	_grid()
	gizmo = load(get_script().resource_path.get_base_dir().path_join("gizmo.gd")).new()
	add_child(gizmo)
	gizmo.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	gizmo.camera = camera
	gizmo.previewed.connect(_preview)
	gizmo.cancelled.connect(cancel_preview)
	gizmo.committed.connect(func(kind, axis, amount): transformed.emit(kind,axis,amount))
	_update_camera()

func _limit_resolution() -> void:
	# Only an isolated <=1024px viewport is rendered, including large/HiDPI UI.
	stretch_shrink = maxi(1,ceili(maxf(size.x,size.y)/1024.0))

func clear() -> void:
	gizmo.cancel()
	for node in parts.get_children():
		node.free()
	_nodes.clear()
	_bodies.clear()
	_originals.clear()
	_selection_bounds.clear()

func add_meshes(rows: Array, materials: Dictionary, hidden: Dictionary) -> void:
	for row in rows:
		var mesh := ArrayMesh.new()
		var editable_mesh: bool = row.has("surfaces")
		if editable_mesh:
			for surface_data in row["surfaces"]:
				mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, _surface_arrays(surface_data))
				mesh.surface_set_material(mesh.get_surface_count() - 1,
					_create_material(surface_data.get("material_data", materials.get(surface_data.get("material", ""), {}))))
		else:
			mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, _surface_arrays(row))
		var node := MeshInstance3D.new()
		node.mesh = mesh
		node.set_meta("modeling_editable_mesh", editable_mesh)
		if not editable_mesh:
			var material := _create_material(materials.get(row.get("material", ""), {}))
			node.material_override = material
			node.set_meta("modeling_material",material)
		_apply_diagnostic_material(node, diagnostic_mode_name)
		parts.add_child(node)
		node.visible = not hidden.get(row["id"],false)
		var body := StaticBody3D.new()
		body.set_meta("modeling_id",row["id"])
		if editable_mesh:
			body.set_meta("modeling_face_provenance", row.get("provenance", []))
		body.collision_layer = 1 if node.visible else 0
		var shape := CollisionShape3D.new()
		shape.shape = mesh.create_trimesh_shape()
		node.add_child(body)
		body.add_child(shape)
		_nodes[row["id"]] = node
		_bodies[row["id"]] = body

func _surface_arrays(row: Dictionary) -> Array:
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	var vertices := PackedVector3Array()
	var normals := PackedVector3Array()
	for p in row.get("vertices", []): vertices.append(Vector3(p[0],p[1],p[2]))
	for n in row.get("normals", []): normals.append(Vector3(n[0],n[1],n[2]))
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	var uvs := PackedVector2Array()
	for uv in row.get("uvs", []): uvs.append(Vector2(uv[0],uv[1]))
	if not uvs.is_empty(): arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = PackedInt32Array(row.get("indices", []))
	return arrays

func _create_material(data: Dictionary) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	var color: Array = data.get("color", [.6,.65,.7,1])
	material.albedo_color = Color(color[0],color[1],color[2],color[3])
	# Match publication: material color alpha opts in to blending, not PNG presence.
	if color[3] < 1.0: material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.metallic = data.get("metallic", 0.0)
	material.roughness = data.get("roughness", .7)
	var binding = data.get("texture")
	if binding is Dictionary:
		# PNG decode only: never ResourceLoader on arbitrary project resources/scripts.
		var image := Image.new()
		var file := FileAccess.open(binding.path,FileAccess.READ)
		var png := PackedByteArray()
		if file != null and file.get_length() <= 4*1024*1024: png = file.get_buffer(file.get_length())
		if png.size() >= 24 and png.slice(0,8) == PackedByteArray([137,80,78,71,13,10,26,10]) and png.slice(16,20).hex_encode().hex_to_int() <= 256 and png.slice(20,24).hex_encode().hex_to_int() <= 256 and image.load_png_from_buffer(png) == OK:
			material.albedo_texture = ImageTexture.create_from_image(image)
			material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST if binding.filter == "nearest" else BaseMaterial3D.TEXTURE_FILTER_LINEAR
			material.texture_repeat = binding.repeat
	return material

func _apply_diagnostic_material(node: MeshInstance3D, mode: String) -> void:
	if mode == "materials":
		node.material_override = null if node.get_meta("modeling_editable_mesh", false) else node.get_meta("modeling_material")
	else:
		node.material_override = _diagnostics.material(mode)

func selection_from_hit(hit: Dictionary) -> Dictionary:
	var collider = hit.get("collider")
	if not is_instance_valid(collider) or not collider is StaticBody3D:
		return {}
	var id_value = collider.get_meta("modeling_id", "")
	if not id_value is String or id_value.is_empty() or not _nodes.has(id_value):
		return {}
	if not _bodies.has(id_value) or collider != _bodies[id_value] or collider.get_parent() != _nodes[id_value]:
		return {}
	var result := {"id": id_value, "element_id": id_value}
	if not collider.has_meta("modeling_face_provenance"):
		return result
	var face_index = hit.get("face_index", -1)
	var provenance = collider.get_meta("modeling_face_provenance")
	if not face_index is int or not provenance is Array or face_index < 0 or face_index >= provenance.size():
		return {}
	if not provenance[face_index] is Dictionary:
		return {}
	var source: Dictionary = provenance[face_index]
	if not source.has("face_id") or not source.has("corner_ids") \
			or not source["face_id"] is String or source["face_id"].is_empty() \
			or not source["corner_ids"] is Array or source["corner_ids"].size() != 3:
		return {}
	for corner_id in source["corner_ids"]:
		if not corner_id is String or corner_id.is_empty(): return {}
	return {"id": id_value, "element_id": id_value, "face_id": source["face_id"],
		"corner_ids": source["corner_ids"].duplicate()}

func selection(placement: Dictionary, editable: bool) -> void:
	gizmo.cancel()
	_selected_ids = placement.get("descendant_ids",[])
	_selection_bounds = placement.get("bounds",{}).duplicate(true)
	var p: Array = placement.get("pivot_world",[0,0,0])
	gizmo.pivot = Vector3(p[0],p[1],p[2])
	gizmo.enabled = editable and not placement.is_empty()
	_preview_pivot = gizmo.pivot
	_originals.clear()
	for id in _selected_ids:
		if _nodes.has(id):
			_originals[id] = _nodes[id].transform

func cancel_preview() -> void:
	for id in _originals:
		if _nodes.has(id):
			_nodes[id].transform = _originals[id]

func _preview(kind: String, axis: int, amount: float) -> void:
	var vector: Vector3 = [Vector3.RIGHT, Vector3.UP, Vector3.BACK][axis]
	var transform := Transform3D.IDENTITY
	if kind == "translate":
		transform.origin = vector * amount
	elif kind == "rotate":
		transform = Transform3D(Basis(vector,deg_to_rad(amount)),Vector3.ZERO)
	else:
		var scale_value := Vector3.ONE
		scale_value[axis] = amount
		transform.basis = Basis.from_scale(scale_value)
	if kind != "translate":
		transform.origin = _preview_pivot - transform.basis * _preview_pivot
	for id in _originals:
		_nodes[id].transform = transform * _originals[id]

func projection(name_value: String) -> void:
	_projection = name_value
	if name_value == "Спереди": yaw = PI; pitch = 0
	if name_value == "Сбоку": yaw = PI/2; pitch = 0
	if name_value == "Сверху": yaw = 0; pitch = -PI/2 + .0001
	if name_value == "Изометрия": yaw = PI/4; pitch = -.61548
	_update_camera()

func diagnostic_mode(mode: String) -> bool:
	if mode not in ["materials","opaque","uv_grid"]: return false
	diagnostic_mode_name = mode
	for node in _nodes.values():
		_apply_diagnostic_material(node, mode)
	return true

func face_view(face: String) -> void:
	var angles := {"front/-Z":Vector2(PI,0),"back/+Z":Vector2.ZERO,
		"left/-X":Vector2(-PI/2,0),"right/+X":Vector2(PI/2,0),
		"top/+Y":Vector2(0,-PI/2+.0001),"bottom/-Y":Vector2(0,PI/2-.0001)}
	if not angles.has(face): return
	_projection = "Грань"
	yaw = angles[face].x
	pitch = angles[face].y
	if not _selection_bounds.is_empty(): fit(_selection_bounds)
	else: _update_camera()

func fit(bounds_value) -> void:
	if bounds_value is Dictionary:
		var c: Array = bounds_value["center"]
		var s: Array = bounds_value["size"]
		target = Vector3(c[0],c[1],c[2])
		distance = maxf(.2, Vector3(s[0],s[1],s[2]).length() * 1.5)
	_update_camera()

func _update_camera() -> void:
	camera.projection = Camera3D.PROJECTION_PERSPECTIVE if _projection == "Перспектива" else Camera3D.PROJECTION_ORTHOGONAL
	camera.size = distance * .8
	camera.position = target + Vector3(sin(yaw)*cos(pitch),-sin(pitch),cos(yaw)*cos(pitch)) * distance
	camera.look_at(target,Vector3.UP)
	# A fixed 10,000,000 far plane makes the float projection singular in
	# Compatibility at meter scale. Keep a bounded ratio at every zoom level.
	camera.near = maxf(.00001,distance * .001)
	camera.far = maxf(1.0,distance * 10.0)

func _gui_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and event.keycode == KEY_ESCAPE:
		gizmo.cancel()
		accept_event()
		return
	if gizmo.pointer(event):
		accept_event()
		return
	if event is InputEventMouseButton:
		grab_focus()
		if event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN] and event.pressed:
			distance = clampf(distance * (.85 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 1.18),.05,1000000)
			_update_camera()
		if event.button_index == MOUSE_BUTTON_LEFT and event.pressed:
			var world := view.find_world_3d()
			if world == null: return
			var point: Vector2 = event.position * Vector2(view.size) / size.max(Vector2.ONE)
			var origin := camera.project_ray_origin(point)
			var end := origin + camera.project_ray_normal(point) * camera.far
			var hit := world.direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(origin,end))
			if not hit.is_empty():
				var selection_data := selection_from_hit(hit)
				if not selection_data.is_empty():
					if selection_data.has("face_id"):
						component_selected.emit(selection_data["id"],selection_data["face_id"],selection_data["corner_ids"])
					else:
						selected.emit(selection_data["id"])
	if event is InputEventMouseMotion and event.button_mask & MOUSE_BUTTON_MASK_MIDDLE:
		if event.shift_pressed:
			target += (-camera.basis.x * event.relative.x + camera.basis.y * event.relative.y) * distance * .002
		else:
			yaw -= event.relative.x * .01
			pitch = clampf(pitch - event.relative.y * .01,-1.56,1.56)
		_update_camera()

func _grid() -> void:
	var mesh := ImmediateMesh.new()
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.vertex_color_use_as_albedo = true
	mesh.surface_begin(Mesh.PRIMITIVE_LINES,material)
	for i in range(-10,11):
		mesh.surface_set_color(Color(.23,.26,.3) if i != 0 else Color(.4,.5,.8))
		mesh.surface_add_vertex(Vector3(i,0,-10)); mesh.surface_add_vertex(Vector3(i,0,10))
		mesh.surface_set_color(Color(.23,.26,.3) if i != 0 else Color(.8,.4,.4))
		mesh.surface_add_vertex(Vector3(-10,0,i)); mesh.surface_add_vertex(Vector3(10,0,i))
	mesh.surface_end()
	var instance := MeshInstance3D.new()
	instance.mesh = mesh
	view.add_child(instance)
