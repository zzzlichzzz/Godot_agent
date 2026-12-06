extends SceneTree
## Data-only serializer. No project path, script, class or resource path is accepted.
const MAX_UV_COMPONENT := 12000000.0 # Bounds metre-tile ranges from valid geometry in the +/-1e6m world cube.
var _id_pattern := RegEx.create_from_string("^[A-Za-z0-9_-]{1,64}$")

func _initialize() -> void:
	var header := OS.read_buffer_from_stdin(4)
	if header.size() != 4:
		_fail("invalid")
		return
	var size := header.decode_u32(0)
	if size == 0 or size > 48 * 1024 * 1024:
		_fail("limit")
		return
	var raw := OS.read_buffer_from_stdin(size)
	var packet: Variant = JSON.parse_string(raw.get_string_from_utf8())
	if raw.size() != size or not packet is Dictionary or packet.keys().size() != 2:
		_fail("invalid")
		return
	if not packet.has("spec") or not packet.has("max_output_bytes") or not _valid(packet.spec):
		_fail("invalid")
		return
	var limit := int(packet.max_output_bytes)
	if limit <= 0 or limit > 64 * 1024 * 1024:
		_fail("invalid")
		return
	var root := _assemble(packet.spec)
	var packed := PackedScene.new()
	var status := packed.pack(root)
	if status == OK:
		status = ResourceSaver.save(packed, "res://model.tscn")
	root.free()
	if status != OK:
		_fail("serialize")
		return
	var file := FileAccess.open("res://model.tscn", FileAccess.READ)
	if file == null or file.get_length() > limit:
		_fail("limit")
		return
	var text := file.get_as_text()
	file.close()
	# Godot 4.6 writes random, editor-oriented node IDs with no public setter.
	# Preserve our stable metadata; remove only these generated node-header tokens.
	var pattern := RegEx.create_from_string(" unique_id=[0-9]+(?=\\]$)")
	var lines := text.split("\n")
	for i in lines.size():
		if lines[i].begins_with("[node "):
			lines[i] = pattern.sub(lines[i], "", true)
	print("GDMODEL:", Marshalls.raw_to_base64("\n".join(lines).to_utf8_buffer()))
	quit()

func _fail(reason: String) -> void:
	print("GDMODEL_ERROR:", reason)
	quit(2)

func _fields(value: Variant, fields: Array) -> bool:
	if not value is Dictionary or value.keys().size() != fields.size():
		return false
	for field in fields:
		if not value.has(field):
			return false
	return true

func _id(value: Variant) -> bool:
	return value is String and _id_pattern.search(value) != null

func _vector(value: Variant, count: int, max_abs: float = 1000000.0) -> bool:
	if not value is Array or value.size() != count:
		return false
	for n in value:
		if (not n is float and not n is int) or not is_finite(float(n)) or abs(float(n)) > max_abs:
			return false
	return true

func _texture(value: Variant) -> bool:
	if value == null: return true
	if not _fields(value,["path","source","filter","repeat"]): return false
	for key in ["path","source"]:
		var path = value[key]
		if key == "source" and path == null: continue
		if not path is String or path.length() > 240 or not path.begins_with("res://") or path.simplify_path() != path: return false
		if not path.ends_with(".png" if key == "path" else ".gagraphics.json"): return false
		for index in path.length():
			if path.unicode_at(index) < 32: return false
	return value.filter in ["nearest","linear"] and value.repeat is bool

func _valid(spec: Variant) -> bool:
	var spec_fields := ["schema_version", "model_id", "name", "revision", "source_sha256", "materials", "elements"]
	if spec is Dictionary and _version(spec.get("schema_version"), [2, 4]): spec_fields.append("optimization")
	# JSON numbers are floats; Array membership/equality is type-sensitive in Godot.
	if not _fields(spec, spec_fields) or not _version(spec.schema_version, [1, 2, 3, 4]):
		return false
	var version := int(spec.schema_version)
	if version in [2, 4] and not _optimization(spec.optimization): return false
	if not spec.get("materials") is Array or not spec.get("elements") is Array:
		return false
	if spec.elements.size() > 1000 or spec.materials.size() > 256:
		return false
	var materials := {}
	for mat in spec.materials:
		var fields = ["id", "name", "color", "metallic", "roughness"]
		if mat is Dictionary and mat.has("texture"): fields.append("texture")
		if not _fields(mat, fields) or not _id(mat.id) or not _texture(mat.get("texture")):
			return false
		if not _vector(mat.get("color"), 4) or not mat.get("name") is String:
			return false
		for scalar in [mat.get("metallic"), mat.get("roughness")]:
			if (not scalar is float and not scalar is int) or not is_finite(float(scalar)):
				return false
		materials[mat.id] = mat
	var groups := {null: true}
	var ids := {}
	var triangles := 0
	var vertices := 0
	var sources := {}
	var compiled_groups := {}
	var ordinary_meshes := 0
	var editable_meshes := 0
	for row in spec.elements:
		var row_fields := ["id", "type", "name", "parent", "position", "basis", "pivot", "material", "visible", "locked", "mesh"]
		if row is Dictionary and row.get("type") == "mesh" and version in [2, 4]: row_fields.append("source_ids")
		if not _fields(row, row_fields) or not _id(row.id):
			return false
		if ids.has(row.id) or not row.get("name") is String or not groups.has(row.get("parent")):
			return false
		if not row.get("visible") is bool or not row.get("locked") is bool:
			return false
		if not _vector(row.get("position"), 3) or not _vector(row.get("basis"), 9) or not _vector(row.get("pivot"), 3):
			return false
		ids[row.id] = true
		if row.get("type") == "group":
			if row.get("mesh") != null:
				return false
			groups[row.id] = true
			continue
		var surfaces: Array
		if row.type == "mesh":
			if version not in [2, 4] or row.material != null or row.parent == null: return false
			if not row.visible or compiled_groups.has(row.parent): return false
			compiled_groups[row.parent] = true
			for n in row.position + row.pivot:
				if n != 0: return false
			for index in 9:
				if row.basis[index] != (1 if index % 4 == 0 else 0): return false
			if not row.source_ids is Array or row.source_ids.size() < 2 or row.source_ids.size() > 1000: return false
			for source in row.source_ids:
				if not _id(source) or sources.has(source): return false
				sources[source] = true
			if not _fields(row.mesh,["surfaces"]) or not row.mesh.surfaces is Array or row.mesh.surfaces.is_empty() or row.mesh.surfaces.size() > 256: return false
			surfaces = row.mesh.surfaces
		elif row.type == "editable_mesh":
			if version not in [3, 4] or row.material != null: return false
			if not _fields(row.mesh,["front_face","surfaces"]) or row.mesh.front_face != "clockwise": return false
			if not row.mesh.surfaces is Array or row.mesh.surfaces.is_empty() or row.mesh.surfaces.size() > 256: return false
			editable_meshes += 1
			surfaces = row.mesh.surfaces
		else:
			if row.type not in ["box","cylinder"] or not materials.has(row.material): return false
			ordinary_meshes += 1
			surfaces = [row.mesh]
		var surface_materials := {}
		for mesh in surfaces:
			if not _mesh_valid(mesh,row.type in ["mesh", "editable_mesh"],materials,row.type in ["mesh", "editable_mesh"]): return false
			if row.type in ["mesh", "editable_mesh"]:
				if surface_materials.has(mesh.material): return false
				if row.type == "mesh" and materials[mesh.material].color[3] != 1: return false
				surface_materials[mesh.material] = true
			triangles += mesh.indices.size() / 3
			vertices += mesh.vertices.size()
			if triangles > 100000 or vertices > 300000: return false
	for source in sources:
		if ids.has(source): return false
	if version in [2, 4]:
		var stats: Dictionary = spec.optimization
		if spec.elements.size() - compiled_groups.size() + sources.size() > 1000: return false
		if stats.source_meshes != ordinary_meshes + editable_meshes + sources.size() or stats.output_meshes != ordinary_meshes + editable_meshes + compiled_groups.size(): return false
		if stats.static_groups.size() != compiled_groups.size() or compiled_groups.is_empty(): return false
		var selected := {}
		for group in stats.static_groups:
			if selected.has(group) or not compiled_groups.has(group): return false
			selected[group] = true
	if version == 3 and editable_meshes == 0: return false
	if version == 4 and editable_meshes == 0: return false
	return _id(spec.model_id) and spec.name is String and spec.source_sha256 is String and (spec.revision is float or spec.revision is int)

func _optimization(value: Variant) -> bool:
	if not _fields(value,["static_groups","source_meshes","output_meshes"]): return false
	if not value.static_groups is Array or value.static_groups.size() > 100: return false
	for id in value.static_groups:
		if not _id(id): return false
	for count in [value.source_meshes,value.output_meshes]:
		if (not count is float and not count is int) or count != floor(count) or count < 0 or count > 1000: return false
	return value.output_meshes <= value.source_meshes

func _version(value: Variant, accepted: Array) -> bool:
	return (value is float or value is int) and is_finite(float(value)) and float(value) == floor(float(value)) and int(value) in accepted

func _mesh_valid(mesh: Variant, surface_material: bool, materials: Dictionary, compiled: bool = false) -> bool:
	var fields := ["vertices","normals","indices","front_face","uvs"]
	if surface_material: fields.append("material")
	if not _fields(mesh,fields) or mesh.front_face != "clockwise": return false
	if surface_material and not materials.has(mesh.material): return false
	if not mesh.vertices is Array or not mesh.normals is Array or not mesh.indices is Array or not mesh.uvs is Array: return false
	var count: int = mesh.vertices.size()
	if count < 3 or count > (300000 if compiled else 770) or count != mesh.normals.size() or count != mesh.uvs.size(): return false
	if mesh.indices.is_empty() or mesh.indices.size() % 3 != 0: return false
	for uv in mesh.uvs:
		if not _vector(uv,2,MAX_UV_COMPONENT): return false
	for point in mesh.vertices + mesh.normals:
		if not _vector(point,3): return false
	for index in mesh.indices:
		if (not index is float and not index is int) or index != floor(index) or index < 0 or index >= count: return false
	return true

func _v(value: Array) -> Vector3:
	return Vector3(value[0], value[1], value[2])

func _assemble(spec: Dictionary) -> Node3D:
	var root := Node3D.new()
	root.name = "Model"
	root.set_meta("gamodel_id", spec.model_id)
	root.set_meta("gamodel_name", spec.name)
	root.set_meta("gamodel_revision", int(spec.revision))
	root.set_meta("gamodel_source_sha256", spec.source_sha256)
	if spec.has("optimization"): root.set_meta("gamodel_optimization",spec.optimization)
	var materials := {}
	var textures := {}
	for row in spec.materials:
		var mat := StandardMaterial3D.new()
		mat.resource_scene_unique_id = "mat_" + row.id
		mat.resource_name = row.name
		mat.albedo_color = Color(row.color[0], row.color[1], row.color[2], row.color[3])
		mat.metallic = row.metallic
		mat.roughness = row.roughness
		var binding = row.get("texture")
		if binding is Dictionary:
			# Reference-only texture: the isolated serializer never opens the game project.
			# Repeated take_over_path() would evict earlier references to this same PNG.
			if not textures.has(binding.path):
				var texture := PlaceholderTexture2D.new()
				texture.take_over_path(binding.path)
				textures[binding.path] = texture
			mat.albedo_texture = textures[binding.path]
			mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST if binding.filter == "nearest" else BaseMaterial3D.TEXTURE_FILTER_LINEAR
			mat.texture_repeat = binding.repeat
		if row.color[3] < 1.0:
			mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		materials[row.id] = mat
	var frames := {null: root}
	for row in spec.elements:
		var pivot := Node3D.new()
		pivot.name = row.name.validate_node_name() + "__" + row.id
		frames[row.parent].add_child(pivot)
		pivot.owner = root
		pivot.transform = Transform3D(Basis(_v(row.basis.slice(0, 3)), _v(row.basis.slice(3, 6)), _v(row.basis.slice(6, 9))), _v(row.position))
		pivot.visible = row.visible
		pivot.set_meta("gamodel_id", row.id)
		pivot.set_meta("gamodel_name", row.name)
		pivot.set_meta("gamodel_pivot", _v(row.pivot))
		pivot.set_meta("gamodel_locked", row.locked)
		if row.has("source_ids"): pivot.set_meta("gamodel_source_ids",row.source_ids)
		var content: Node3D
		if row.type == "group":
			content = Node3D.new()
			content.name = "_frame"
			frames[row.id] = content
		else:
			var geometry := ArrayMesh.new()
			geometry.resource_scene_unique_id = "mesh_" + row.id
			var surfaces: Array = row.mesh.surfaces if row.type in ["mesh", "editable_mesh"] else [row.mesh]
			for mesh in surfaces:
				var arrays := []
				arrays.resize(Mesh.ARRAY_MAX)
				var vertices := PackedVector3Array()
				var normals := PackedVector3Array()
				for point in mesh.vertices: vertices.append(_v(point))
				for normal in mesh.normals: normals.append(_v(normal))
				arrays[Mesh.ARRAY_VERTEX] = vertices
				arrays[Mesh.ARRAY_NORMAL] = normals
				var uvs := PackedVector2Array()
				for uv in mesh.uvs: uvs.append(Vector2(uv[0],uv[1]))
				arrays[Mesh.ARRAY_TEX_UV] = uvs
				arrays[Mesh.ARRAY_INDEX] = PackedInt32Array(mesh.indices)
				geometry.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
				geometry.surface_set_material(geometry.get_surface_count()-1, materials[mesh.material if row.type in ["mesh", "editable_mesh"] else row.material])
			var instance := MeshInstance3D.new()
			instance.name = "Mesh"
			instance.mesh = geometry
			content = instance
		pivot.add_child(content)
		content.owner = root
		content.position = -_v(row.pivot)
	return root
