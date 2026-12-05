@tool
extends SubViewportContainer
signal selected(id: String)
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
var _selected_ids: Array = []
var _originals: Dictionary = {}
var _preview_pivot := Vector3.ZERO
var _projection := "Перспектива"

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
	_originals.clear()

func add_meshes(rows: Array, materials: Dictionary, hidden: Dictionary) -> void:
	for row in rows:
		var arrays: Array = []
		arrays.resize(Mesh.ARRAY_MAX)
		var vertices := PackedVector3Array()
		var normals := PackedVector3Array()
		for p in row["vertices"]:
			vertices.append(Vector3(p[0],p[1],p[2]))
		for n in row["normals"]:
			normals.append(Vector3(n[0],n[1],n[2]))
		arrays[Mesh.ARRAY_VERTEX] = vertices
		arrays[Mesh.ARRAY_NORMAL] = normals
		var uvs := PackedVector2Array()
		for uv in row.get("uvs",[]): uvs.append(Vector2(uv[0],uv[1]))
		if not uvs.is_empty(): arrays[Mesh.ARRAY_TEX_UV] = uvs
		arrays[Mesh.ARRAY_INDEX] = PackedInt32Array(row["indices"])
		var mesh := ArrayMesh.new()
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
		var material := StandardMaterial3D.new()
		var data: Dictionary = materials.get(row["material"], {})
		var color: Array = data.get("color", [.6,.65,.7,1])
		material.albedo_color = Color(color[0],color[1],color[2],color[3])
		# Match publication: material color alpha opts in to blending, not PNG presence.
		if material.albedo_color.a < 1.0:
			material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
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
		var node := MeshInstance3D.new()
		node.mesh = mesh
		node.material_override = material
		parts.add_child(node)
		node.visible = not hidden.get(row["id"],false)
		var body := StaticBody3D.new()
		body.set_meta("modeling_id",row["id"])
		body.collision_layer = 1 if node.visible else 0
		var shape := CollisionShape3D.new()
		shape.shape = mesh.create_trimesh_shape()
		node.add_child(body)
		body.add_child(shape)
		_nodes[row["id"]] = node

func selection(placement: Dictionary, editable: bool) -> void:
	gizmo.cancel()
	_selected_ids = placement.get("descendant_ids",[])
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
	if name_value == "Спереди": yaw = 0; pitch = 0
	if name_value == "Сбоку": yaw = PI/2; pitch = 0
	if name_value == "Сверху": yaw = 0; pitch = -PI/2 + .0001
	if name_value == "Изометрия": yaw = PI/4; pitch = -.61548
	_update_camera()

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
			if not hit.is_empty(): selected.emit(str(hit["collider"].get_meta("modeling_id","")))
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
