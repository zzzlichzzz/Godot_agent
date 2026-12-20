extends "../native/agent_scene_executor.gd"
# ADR-0115/0139: native spatial setters persist through offsets or transform.
# ADR-0138: exported Node fields use Godot's native object/NodePath round trip.
# ADR-0140: verified property overrides stay in the containing scene.
const POSITION_OFFSETS = ["offset_left", "offset_top", "offset_right", "offset_bottom"]
var _position_targets: Array[Control] = []
var _spatial_transform_targets: Array[Node3D] = []
var _primitive_node: Node
var _extensions: Array[Node] = []
var _overridden_fields: Dictionary = {}
var _node_ports: Dictionary = {}
var _port_aliases: Dictionary = {}
var _linked_root_scripts: Dictionary = {}

func _open_target(action: Dictionary, expected_hash: String, for_preview: bool) -> Dictionary:
	_port_aliases = action.get("_node_port_aliases", {})
	_linked_root_scripts = action.get("_linked_root_scripts", {})
	return super._open_target(action, expected_hash, for_preview)

func _apply_operation(root: Node, operation: Dictionary) -> Dictionary:
	if operation.get("op") != "instantiate_scene":
		return super._apply_operation(root, operation)
	if not _t1_owned_overlay():
		return _fail("invalid_operation", "Вставка сцены доступна только в изолированном overlay")
	var parent := _node(root, str(operation["parent"]))
	if parent == null or not _is_local(root, parent):
		return _fail("invalid_parent", "Родитель не принадлежит редактируемой сцене")
	var node_name := str(operation["name"])
	if parent.has_node(NodePath(node_name)):
		return _fail("node_exists", "Узел уже существует: " + node_name)
	var source := str(operation["source_scene"])
	var packed := ResourceLoader.load(source, "PackedScene", ResourceLoader.CACHE_MODE_IGNORE) as PackedScene
	if packed == null:
		return _fail("load_failed", "Не удалось загрузить PackedScene")
	var instance := packed.instantiate(PackedScene.GEN_EDIT_STATE_INSTANCE)
	if instance == null:
		return _fail("instantiate_failed", "Не удалось создать экземпляр PackedScene")
	instance.name = node_name
	parent.add_child(instance)
	instance.owner = root
	return {"ok": true, "summary": "Вставлен %s → %s" % [source, _path(root, instance)]}

func _is_local(root: Node, node: Node) -> bool:
	return (node != null and node == _primitive_node) or super._is_local(root, node)

func _instance_owners(root: Node, node: Node) -> Array[Node]:
	# PackedScene.pack walks the parent tree and skips branches whose owner isn't editable.
	var instances: Array[Node] = []
	var ancestor := node
	while ancestor != null and ancestor != root:
		var instance := ancestor.owner
		if instance != root:
			if instance == null or instance.scene_file_path.is_empty():
				return []
			if not instances.has(instance):
				instances.append(instance)
		ancestor = ancestor.get_parent()
	return instances if ancestor == root else []

func _mark_editable(root: Node, instances: Array[Node]) -> void:
	for instance in instances:
		root.set_editable_instance(instance, true)

func _add_node(root: Node, operation: Dictionary) -> Dictionary:
	var parent := _node(root, str(operation.get("parent", "")))
	if parent == null or super._is_local(root, parent) or not _t1_owned_overlay():
		return super._add_node(root, operation)
	var instances := _instance_owners(root, parent)
	if instances.is_empty():
		return super._add_node(root, operation)
	# This exception is scoped to the built-in child creation, not other operations.
	_primitive_node = parent
	var result := super._add_node(root, operation)
	_primitive_node = null
	if bool(result.get("ok", false)):
		_mark_editable(root, instances)
		_extensions.append(parent.get_node(NodePath(str(operation["name"]))))
	return result

func _set_node_property(root: Node, operation: Dictionary) -> Dictionary:
	var node := _node(root, str(operation.get("node", "")))
	if node == null:
		return super._set_node_property(root, operation)
	if super._is_local(root, node):
		return _set_property_value(root, node, operation, false)
	if not _t1_owned_overlay():
		return super._set_node_property(root, operation)
	var instances := _instance_owners(root, node)
	if instances.is_empty():
		return super._set_node_property(root, operation)
	var property_name := str(operation.get("property", ""))
	var previous = node.get(property_name)
	var result := _set_property_value(root, node, operation, true)
	if bool(result.get("ok", false)):
		var value = node.get(property_name)
		if typeof(previous) != typeof(value) or previous != value:
			_mark_editable(root, instances)
		var fields: Dictionary = _overridden_fields.get(node, {})
		fields[property_name] = true
		_overridden_fields[node] = fields
	return result

func _set_storage_override(root: Node, node: Node, operation: Dictionary) -> Dictionary:
	var property_name := str(operation.get("property", ""))
	for info in node.get_property_list():
		if str(info.get("name")) == property_name:
			if (int(info.get("usage", 0)) & PROPERTY_USAGE_READ_ONLY) != 0:
				return _fail("property_forbidden", "Свойство доступно только для чтения")
			break
	# Retain the frozen primitive's STORAGE, reserved-name and Variant checks.
	_primitive_node = node
	var result := super._set_node_property(root, operation)
	_primitive_node = null
	if not bool(result.get("ok", false)):
		return result
	var expected = _decode_variant(operation["value"]).get("value")
	var actual = node.get(property_name)
	if typeof(actual) == TYPE_FLOAT and (typeof(expected) == TYPE_FLOAT or typeof(expected) == TYPE_INT):
		if is_equal_approx(float(actual), float(expected)):
			return result
	elif typeof(actual) == typeof(expected) and actual == expected:
		return result
	return _fail("property_rejected", "Godot не назначил значение переопределяемого свойства")

func _set_property_value(root: Node, node: Node, operation: Dictionary, instance_override: bool) -> Dictionary:
	var property_name := str(operation.get("property", ""))
	var tagged: Dictionary = operation.get("value", {})
	var script := node.get_script() as GDScript
	if script != null and tagged.get("type") == "NodePath" and _t1_owned_overlay():
		for info in script.get_script_property_list():
			if str(info.get("name")) == property_name and int(info.get("type")) == TYPE_OBJECT \
					and int(info.get("hint", 0)) == PROPERTY_HINT_NODE_TYPE:
				return _bind_port(root, node, property_name, info, str(tagged.get("value")))
	if property_name == "position" and node is Node3D and _t1_owned_overlay():
		return _set_spatial_position(root, node, tagged)
	if property_name in ["rotation", "rotation_degrees", "scale"] and node is Node3D and _t1_owned_overlay():
		return _set_spatial_basis(root, node, property_name, tagged)
	if property_name != "position" or not node is Control:
		var result := _set_storage_override(root, node, operation) if instance_override else super._set_node_property(root, operation)
		if bool(result.get("ok")) and _node_ports.has(node):
			_node_ports[node].erase(property_name)
		return result
	var control := node as Control
	if not _position_layout_supported(control):
		return _fail("property_rejected", "Control.position требует нулевых anchors и свободной LTR-раскладки")
	var stored: Array[String] = []
	for info in node.get_property_list():
		var name := str(info.get("name", ""))
		if name in POSITION_OFFSETS and int(info.get("type", TYPE_NIL)) == TYPE_FLOAT \
				and (int(info.get("usage", 0)) & PROPERTY_USAGE_STORAGE) != 0 \
				and (int(info.get("usage", 0)) & PROPERTY_USAGE_READ_ONLY) == 0:
			stored.append(name)
	if stored.size() != POSITION_OFFSETS.size():
		return _fail("property_missing", "Сохраняемые offsets Control не найдены")
	var decoded := _decode_variant(operation.get("value", {}))
	if not bool(decoded.get("ok", false)):
		return decoded
	if typeof(decoded.get("value")) != TYPE_VECTOR2:
		return _fail("property_type", "Control.position требует Vector2")
	var point: Vector2 = decoded["value"]
	if not point.is_finite():
		return _fail("property_rejected", "Control.position требует конечные координаты")
	control.position = point
	if not control.position.is_equal_approx(point):
		return _fail("property_rejected", "Control.position не совпала со значением")
	if not _position_targets.has(control):
		_position_targets.append(control)
	return {"ok": true, "summary": "Изменено %s.position" % _path(root, control)}

func _set_spatial_position(root: Node, node: Node3D, tagged: Dictionary) -> Dictionary:
	if not _spatial_transform_is_stored(node):
		return _fail("property_missing", "Сохраняемый Transform3D не найден")
	var decoded := _decode_variant(tagged)
	if not bool(decoded.get("ok", false)):
		return decoded
	if typeof(decoded.get("value")) != TYPE_VECTOR3:
		return _fail("property_type", "Node3D.position требует Vector3")
	var point: Vector3 = decoded["value"]
	if not point.is_finite():
		return _fail("property_rejected", "Node3D.position требует конечные координаты")
	var expected := node.transform
	expected.origin = point
	node.position = point
	if not node.transform.is_equal_approx(expected):
		return _fail("property_rejected", "Godot не изменил origin с сохранением basis")
	if not _spatial_transform_targets.has(node):
		_spatial_transform_targets.append(node)
	return {"ok": true, "summary": "Изменено %s.position" % _path(root, node)}

func _set_spatial_basis(root: Node, node: Node3D, property_name: String, tagged: Dictionary) -> Dictionary:
	if not _spatial_transform_is_stored(node):
		return _fail("property_missing", "Сохраняемый Transform3D не найден")
	var decoded := _decode_variant(tagged)
	if not bool(decoded.get("ok", false)):
		return decoded
	if typeof(decoded.get("value")) != TYPE_VECTOR3:
		return _fail("property_type", "Node3D.%s требует Vector3" % property_name)
	var value: Vector3 = decoded["value"]
	if not value.is_finite():
		return _fail("property_rejected", "Node3D.%s требует конечные компоненты" % property_name)
	var previous_position := node.position
	var previous_rotation := node.rotation
	var previous_scale := node.scale
	node.set(property_name, value)
	var actual: Vector3 = node.get(property_name)
	var unchanged := node.rotation.is_equal_approx(previous_rotation) if property_name == "scale" \
			else node.scale.is_equal_approx(previous_scale)
	if not actual.is_equal_approx(value) or not node.position.is_equal_approx(previous_position) or not unchanged:
		return _fail("property_rejected", "Godot не сохранил %s с неизменными остальными компонентами" % property_name)
	if not _spatial_transform_targets.has(node):
		_spatial_transform_targets.append(node)
	return {"ok": true, "summary": "Изменено %s.%s" % [_path(root, node), property_name]}

func _spatial_transform_is_stored(node: Node3D) -> bool:
	for info in node.get_property_list():
		if str(info.get("name", "")) == "transform":
			var usage := int(info.get("usage", 0))
			return int(info.get("type", TYPE_NIL)) == TYPE_TRANSFORM3D \
					and (usage & PROPERTY_USAGE_STORAGE) != 0 and (usage & PROPERTY_USAGE_READ_ONLY) == 0
	return false

func _script_identity(node: Node) -> String:
	var script := node.get_script() as Script
	if script != null:
		return script.resource_path
	return str(_linked_root_scripts.get(node.scene_file_path, ""))

func _alias_matches(node: Node, property_name: String, target: Node) -> bool:
	var ports: Dictionary = _port_aliases.get(_script_identity(node), {})
	return not ports.has(property_name) or ports[property_name] == _script_identity(target)

func _bind_port(root: Node, node: Node, property_name: String, info: Dictionary, path: String) -> Dictionary:
	var usage := int(info.get("usage", 0))
	if (usage & PROPERTY_USAGE_STORAGE) == 0 or (usage & PROPERTY_USAGE_READ_ONLY) != 0 \
			or property_name in ["owner", "name", "script", "scene_file_path"]:
		return _fail("property_forbidden", "Ссылка требует сохраняемого поля")
	var target := _node(root, path)
	if target == null or (target != root and not root.is_ancestor_of(target)):
		return _fail("invalid_target", "Узел для ссылки не найден в редактируемой сцене")
	# Editor placeholder instances keep the native Node hint, not class_name.
	var kind := str(info.get("hint_string", ""))
	if not ClassDB.class_exists(kind) or not ClassDB.is_parent_class(kind, "Node") \
			or not target.is_class(kind) or not _alias_matches(node, property_name, target):
		return _fail("property_type", "Узел не соответствует типу экспортированного поля")
	node.set(property_name, target)
	if node.get(property_name) != target:
		return _fail("property_rejected", "Godot не назначил ссылку на узел")
	var fields: Dictionary = _node_ports.get(node, {})
	fields[property_name] = target
	_node_ports[node] = fields
	return {"ok": true, "summary": "Назначено %s.%s → %s" % [_path(root, node), property_name, path]}

func _ports_survived(root: Node, restored: Node, bindings: Dictionary) -> bool:
	for node in bindings:
		var copy := _node(restored, _path(root, node))
		for property_name in bindings[node]:
			var target: Node = bindings[node][property_name]
			var copy_target := _node(restored, _path(root, target))
			if copy == null or copy_target == null or copy.get(property_name) != copy_target \
					or not _alias_matches(copy, property_name, copy_target):
				return false
	return true

func _semantic_hash(root: Node, operations: Array) -> String:
	var other: Array = []
	var reference_rows: Array[String] = []
	for operation in operations:
		if operation.get("op") == "set_node_property":
			var node := _node(root, str(operation["node"]))
			var target = node.get(operation["property"]) if node != null else null
			if target is Node:
				# Node instance IDs differ between preview and execute. Compare scene paths.
				reference_rows.append(JSON.stringify([_path(root, node), operation["property"], _path(root, target)]))
				continue
		other.append(operation)
	var base := super._semantic_hash(root, other)
	if reference_rows.is_empty():
		return base
	reference_rows.sort()
	return _sha256(JSON.stringify([base, reference_rows]).to_utf8_buffer())

func _position_layout_supported(control: Control) -> bool:
	if control.get_parent() is Container or control.is_layout_rtl():
		return false
	for side in [SIDE_LEFT, SIDE_TOP, SIDE_RIGHT, SIDE_BOTTOM]:
		if not is_zero_approx(control.get_anchor(side)):
			return false
	return true

func _same_origin(root: Node, node: Node, restored: Node, copy: Node) -> bool:
	if copy == null or copy.get_class() != node.get_class():
		return false
	if node == root:
		return copy == restored
	var copy_owner := _node(restored, _path(root, node.owner)) if node.owner != null else null
	return copy_owner != null and copy.owner == copy_owner and copy.scene_file_path == node.scene_file_path

func _overrides_survived(root: Node, restored: Node, overrides: Dictionary) -> bool:
	for node in overrides:
		var copy := _node(restored, _path(root, node))
		if not _same_origin(root, node, restored, copy) or _script_identity(node) != _script_identity(copy):
			return false
		for instance in _instance_owners(root, node):
			if not _same_origin(root, instance, restored, _node(restored, _path(root, instance))):
				return false
		for field in overrides[node]:
			if (node is Node3D and field in ["position", "rotation", "rotation_degrees", "scale"]) \
					or (node is Control and field == "position"):
				continue  # Backing transform/offsets are tested separately.
			var expected = node.get(field)
			if expected is Node:
				expected = _node(restored, _path(root, expected))
				if expected == null:
					return false
			var actual = copy.get(field)
			if typeof(actual) != typeof(expected) or actual != expected:
				return false
	return true

func _apply_operations(root: Node, operations: Array, changes: Array[String]) -> Dictionary:
	_position_targets.clear()
	_spatial_transform_targets.clear()
	_extensions.clear()
	_overridden_fields.clear()
	_node_ports.clear()
	var applied := super._apply_operations(root, operations, changes)
	var controls := _position_targets.duplicate()
	var spatials := _spatial_transform_targets.duplicate()
	var extensions := _extensions.duplicate()
	var overrides := _overridden_fields.duplicate()
	var ports := _node_ports.duplicate()
	_position_targets.clear()
	_spatial_transform_targets.clear()
	_extensions.clear()
	_overridden_fields.clear()
	_node_ports.clear()
	if not bool(applied.get("ok", false)) \
			or (controls.is_empty() and spatials.is_empty() and extensions.is_empty() and ports.is_empty() and overrides.is_empty()):
		return applied
	var packed := PackedScene.new()
	if packed.pack(root) != OK:
		return _fail("pack_failed", "Не удалось проверить повторную загрузку PackedScene")
	var restored := packed.instantiate(PackedScene.GEN_EDIT_STATE_INSTANCE)
	if restored == null:
		return _fail("instantiate_failed", "Не удалось проверить повторную загрузку PackedScene")
	if not _ports_survived(root, restored, ports):
		restored.free()
		return _fail("postcondition_failed", "PackedScene не сохранил ссылку на узел")
	if not _overrides_survived(root, restored, overrides):
		restored.free()
		return _fail("postcondition_failed", "PackedScene не сохранил локальное переопределение")
	for child in extensions:
		var copy := _node(restored, _path(root, child))
		if copy == null or copy.owner != restored or copy.get_class() != child.get_class():
			restored.free()
			return _fail("postcondition_failed", "PackedScene не сохранил локальный дочерний узел")
	for node in spatials:
		var copy := _node(restored, _path(root, node)) as Node3D
		if not _same_origin(root, node, restored, copy) or not copy.transform.is_equal_approx(node.transform):
			restored.free()
			return _fail("postcondition_failed", "PackedScene не сохранил Node3D.transform")
	var valid := true
	for control in controls:
		if not is_instance_valid(control):
			continue
		if not _position_layout_supported(control):
			valid = false
			break
		var copy := _node(restored, _path(root, control)) as Control
		if copy == null or not copy.position.is_equal_approx(control.position):
			valid = false
			break
		for name in POSITION_OFFSETS:
			if not is_equal_approx(float(copy.get(name)), float(control.get(name))):
				valid = false
				break
	restored.free()
	if not valid:
		return _fail("postcondition_failed", "PackedScene не сохранил Control.position/offsets")
	return applied
