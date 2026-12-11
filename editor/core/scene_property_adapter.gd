extends "../native/agent_scene_executor.gd"
# ADR-0115: a native Control setter persists position through float offsets.
# All other properties retain the frozen executor's STORAGE/ownership checks.
const POSITION_OFFSETS = ["offset_left", "offset_top", "offset_right", "offset_bottom"]
var _position_targets: Array[Control] = []
var _extension_parent: Node
var _extensions: Array[Node] = []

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
	return (node != null and node == _extension_parent) or super._is_local(root, node)

func _add_node(root: Node, operation: Dictionary) -> Dictionary:
	var parent := _node(root, str(operation.get("parent", "")))
	if parent == null or super._is_local(root, parent) or not _t1_owned_overlay():
		return super._add_node(root, operation)
	# PackedScene.pack walks the parent tree and skips branches whose owner isn't editable.
	var instances: Array[Node] = []
	var ancestor := parent
	while ancestor != null and ancestor != root:
		var instance := ancestor.owner
		if instance != root:
			if instance == null or instance.scene_file_path.is_empty():
				return super._add_node(root, operation)
			if not instances.has(instance):
				instances.append(instance)
		ancestor = ancestor.get_parent()
	if ancestor != root:
		return super._add_node(root, operation)
	# This exception is scoped to the built-in child creation, not other operations.
	_extension_parent = parent
	var result := super._add_node(root, operation)
	_extension_parent = null
	if bool(result.get("ok", false)):
		for instance in instances:
			root.set_editable_instance(instance, true)
		_extensions.append(parent.get_node(NodePath(str(operation["name"]))))
	return result

func _set_node_property(root: Node, operation: Dictionary) -> Dictionary:
	var node := _node(root, str(operation.get("node", "")))
	if str(operation.get("property", "")) != "position" or not node is Control:
		return super._set_node_property(root, operation)
	if not _is_local(root, node):
		return _fail("node_not_local", "Узел не принадлежит этой сцене")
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

func _position_layout_supported(control: Control) -> bool:
	if control.get_parent() is Container or control.is_layout_rtl():
		return false
	for side in [SIDE_LEFT, SIDE_TOP, SIDE_RIGHT, SIDE_BOTTOM]:
		if not is_zero_approx(control.get_anchor(side)):
			return false
	return true

func _apply_operations(root: Node, operations: Array, changes: Array[String]) -> Dictionary:
	_position_targets.clear()
	_extensions.clear()
	var applied := super._apply_operations(root, operations, changes)
	var controls := _position_targets.duplicate()
	var extensions := _extensions.duplicate()
	_position_targets.clear()
	_extensions.clear()
	if not bool(applied.get("ok", false)) or (controls.is_empty() and extensions.is_empty()):
		return applied
	var packed := PackedScene.new()
	if packed.pack(root) != OK:
		return _fail("pack_failed", "Не удалось проверить повторную загрузку PackedScene")
	var restored := packed.instantiate(PackedScene.GEN_EDIT_STATE_INSTANCE)
	if restored == null:
		return _fail("instantiate_failed", "Не удалось проверить повторную загрузку PackedScene")
	for child in extensions:
		var copy := _node(restored, _path(root, child))
		if copy == null or copy.owner != restored or copy.get_class() != child.get_class():
			restored.free()
			return _fail("postcondition_failed", "PackedScene не сохранил локальный дочерний узел")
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
