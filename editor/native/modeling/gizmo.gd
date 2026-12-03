@tool
extends Control
## Screen-space handles preview only. One validated shared operation on release.
signal committed(kind: String, axis: int, amount: float)
signal previewed(kind: String, axis: int, amount: float)
signal cancelled
var camera: Camera3D
var pivot := Vector3.ZERO
var enabled := false
var mode := "translate"
var _axis := -1
var _start := Vector2.ZERO
var _direction := Vector2.ZERO
var _amount := 0.0
var _world_length := 1.0
var _ends: Array[Vector2] = []
var _origin := Vector2.ZERO
const COLORS := [Color(1,.3,.3), Color(.3,1,.4), Color(.4,.6,1)]
const AXES := [Vector3.RIGHT, Vector3.UP, Vector3.BACK]

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_process(true)

func _process(_delta: float) -> void:
	queue_redraw()

func _draw() -> void:
	_ends.clear()
	if not enabled or not is_instance_valid(camera) or camera.is_position_behind(pivot):
		return
	var render_size: Vector2 = camera.get_viewport().get_visible_rect().size
	var display_scale: Vector2 = size / render_size.max(Vector2.ONE)
	_origin = camera.unproject_position(pivot) * display_scale
	_world_length = maxf(.05, camera.global_position.distance_to(pivot) * .18)
	for axis in range(3):
		var end := camera.unproject_position(pivot + AXES[axis] * _world_length) * display_scale
		_ends.append(end)
		draw_line(_origin, end, COLORS[axis], 3.0, true)
		draw_circle(end, 7, COLORS[axis])
		draw_string(get_theme_default_font(), end + Vector2(9,-4), ["X","Y","Z"][axis],
			HORIZONTAL_ALIGNMENT_LEFT, -1, 15, COLORS[axis])

func pointer(event: InputEvent) -> bool:
	if not enabled or _ends.size() != 3:
		return false
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		if event.pressed:
			for axis in range(3):
				if event.position.distance_to(_ends[axis]) < 14:
					_axis = axis
					_start = event.position
					_amount = 1.0 if mode == "scale" else 0.0
					_direction = (_ends[axis] - _origin).normalized()
					return true
		elif _axis >= 0:
			var axis := _axis
			_axis = -1
			if absf(_amount - (1.0 if mode == "scale" else 0.0)) > .000001:
				committed.emit(mode, axis, _amount)
			else:
				cancelled.emit()
			return true
	if event is InputEventMouseMotion and _axis >= 0:
		var pixels: float = (event.position - _start).dot(_direction)
		_amount = pixels / maxf(20.0, _ends[_axis].distance_to(_origin)) * _world_length
		if mode == "rotate":
			_amount = pixels * .5
		elif mode == "scale":
			_amount = maxf(.01, 1.0 + pixels * .01)
		previewed.emit(mode, _axis, _amount)
		return true
	return false

func cancel() -> void:
	_axis = -1
	_amount = 0.0
	cancelled.emit()
