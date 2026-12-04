extends Node3D
## Space/click overrides the automatic presentation; A resumes it.
@onready var chest = $Chest
var automatic := true
var elapsed := 0.0

func _process(delta: float) -> void:
	if not automatic: return
	elapsed += delta
	var phase := fmod(elapsed,6.0)
	chest.set_open(phase >= 1.2 and phase < 4.1)

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		if event.keycode == KEY_SPACE:
			automatic = false; chest.toggle(); get_viewport().set_input_as_handled()
		elif event.keycode == KEY_A:
			automatic = true; elapsed = 0.0
	elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		automatic = false; chest.toggle(); get_viewport().set_input_as_handled()
