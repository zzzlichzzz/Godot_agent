extends Node3D
## Fixed runtime viewer for a saved model. No @tool, file IO, AI or publication.
@export var model_label := "Модель"
const ORBIT_SPEED := 0.007
const PAN_SPEED := 0.0015
var target := Vector3.ZERO
var center := Vector3.ZERO
var span := 1.0
var distance := 3.0
var yaw := -2.35
var pitch := 0.28
var auto_rotate := false
var clip_names: Array[StringName] = []
var clip_picker: OptionButton
var rotation_button: Button
var help_panel: PanelContainer
var player: AnimationPlayer
var rest_transforms: Dictionary = {}
@onready var camera: Camera3D = $Camera3D
@onready var model: Node3D = $Model

func _ready() -> void:
	var bounds := AABB()
	var first := true
	for mesh: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		if mesh.mesh == null or not mesh.is_visible_in_tree(): continue
		var box: AABB = mesh.global_transform * mesh.get_aabb()
		bounds = box if first else bounds.merge(box)
		first = false
	center = bounds.get_center()
	span = maxf(maxf(bounds.size.x, maxf(bounds.size.y, bounds.size.z)), 0.01)
	player = model.find_child("AnimationPlayer", true, false) as AnimationPlayer
	rest_transforms[model] = model.transform
	for part: Node3D in model.find_children("*", "Node3D", true, false):
		rest_transforms[part] = part.transform
	_build_controls()
	reset_view()

func reset_view() -> void:
	target = center
	distance = span * 1.65
	yaw = -2.35
	pitch = 0.28
	_update_camera()

func _process(delta: float) -> void:
	if auto_rotate:
		yaw += delta * 0.35
		_update_camera()

func _update_camera() -> void:
	var direction := Vector3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch))
	camera.global_position = target + direction * distance
	# Tighter clipping helps separated layers; it never repairs coplanar geometry.
	camera.near = maxf(0.0001, minf(span * 0.01, distance * 0.1))
	camera.far = maxf(camera.near * 2.0, distance + target.distance_to(center) + span * 4.0)
	camera.look_at(target, Vector3.UP)

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed:
		if event.button_index == MOUSE_BUTTON_WHEEL_UP:
			distance = maxf(distance / 1.12, span * 0.18)
		elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			distance = minf(distance * 1.12, span * 12.0)
		else: return
		_update_camera()
	elif event is InputEventMouseMotion:
		var panning: bool = (event.button_mask & MOUSE_BUTTON_MASK_MIDDLE) != 0
		panning = panning or (event.shift_pressed and (event.button_mask & MOUSE_BUTTON_MASK_LEFT) != 0)
		if panning:
			var offset: Vector3 = -camera.global_basis.x * event.relative.x + camera.global_basis.y * event.relative.y
			target += offset * distance * PAN_SPEED
		elif (event.button_mask & (MOUSE_BUTTON_MASK_LEFT | MOUSE_BUTTON_MASK_RIGHT)) != 0:
			yaw -= event.relative.x * ORBIT_SPEED
			pitch = clampf(pitch + event.relative.y * ORBIT_SPEED, -1.5, 1.5)
		else: return
		_update_camera()
	elif event is InputEventKey and event.pressed and not event.echo:
		match event.physical_keycode:
			KEY_F, KEY_HOME: reset_view()
			KEY_A:
				rotation_button.button_pressed = not auto_rotate
				_toggle_rotation(rotation_button.button_pressed)
			KEY_SPACE: _play_selected()
			KEY_ESCAPE: _stop_animation()
			KEY_H: help_panel.visible = not help_panel.visible
			_: return
	else: return
	get_viewport().set_input_as_handled()

func _button(row: HBoxContainer, title: String, callback: Callable) -> Button:
	var button := Button.new()
	button.text = title
	button.focus_mode = Control.FOCUS_NONE
	button.pressed.connect(callback)
	row.add_child(button)
	return button

func _view(view_yaw: float, view_pitch: float) -> void:
	target = center
	yaw = view_yaw
	pitch = view_pitch
	_update_camera()

func _toggle_rotation(enabled: bool) -> void:
	auto_rotate = enabled

func _play_selected() -> void:
	if player != null and not clip_names.is_empty():
		player.stop()
		_restore_pose()
		player.play(clip_names[clip_picker.selected])

func _stop_animation() -> void:
	if player != null: player.stop()
	_restore_pose()

func _restore_pose() -> void:
	for part: Node3D in rest_transforms:
		if is_instance_valid(part): part.transform = rest_transforms[part]

func _build_controls() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	help_panel = PanelContainer.new()
	help_panel.position = Vector2(12, 12)
	layer.add_child(help_panel)
	var margin := MarginContainer.new()
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, 10)
	help_panel.add_child(margin)
	var column := VBoxContainer.new()
	margin.add_child(column)
	var title := Label.new()
	title.text = model_label + " — просмотр сохранённой модели"
	column.add_child(title)
	var hint := Label.new()
	hint.text = "ЛКМ / ПКМ: вращение · Колесо: масштаб\nСКМ / Shift + ЛКМ: сдвиг · F: исходный вид\nA: автовращение · Пробел: анимация · Esc: стоп · H: скрыть панель"
	column.add_child(hint)
	var row := HBoxContainer.new()
	column.add_child(row)
	_button(row, "Спереди", _view.bind(PI, 0.12))
	_button(row, "Сзади", _view.bind(0.0, 0.12))
	_button(row, "Слева", _view.bind(-PI * 0.5, 0.12))
	_button(row, "Справа", _view.bind(PI * 0.5, 0.12))
	_button(row, "Сверху", _view.bind(PI, 1.5))
	_button(row, "Сброс", reset_view)
	var animation_row := HBoxContainer.new()
	column.add_child(animation_row)
	clip_picker = OptionButton.new()
	clip_picker.focus_mode = Control.FOCUS_NONE
	clip_picker.custom_minimum_size.x = 230
	animation_row.add_child(clip_picker)
	if player != null:
		for clip in player.get_animation_list():
			if clip != "RESET":
				clip_names.append(clip)
				clip_picker.add_item(clip)
	clip_picker.disabled = clip_names.is_empty()
	if clip_names.is_empty(): clip_picker.add_item("Нет сохранённых анимаций")
	_button(animation_row, "Играть", _play_selected).disabled = clip_names.is_empty()
	_button(animation_row, "Стоп", _stop_animation).disabled = clip_names.is_empty()
	rotation_button = _button(animation_row, "Автовращение", func(): pass)
	rotation_button.toggle_mode = true
	rotation_button.toggled.connect(_toggle_rotation)
	var warning := Label.new()
	warning.text = "Просмотр не исправляет геометрию и не подтверждает отсутствие пересечений."
	warning.add_theme_font_size_override("font_size", 12)
	column.add_child(warning)
