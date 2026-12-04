extends Node3D
## Runtime integration around an unchanged MCP-exported model.
signal opened_changed(value: bool)
var opened := false
@onready var animation_player: AnimationPlayer = $AnimationPlayer

func set_open(value: bool) -> void:
	if value == opened: return
	opened = value
	animation_player.play("open" if value else "close",0.15)
	opened_changed.emit(value)

func toggle() -> void:
	set_open(not opened)
