@tool
extends "../modeling/publication.gd"
## Animation export uses the same immutable preview/confirm/rollback funnel.

func _init() -> void:
	automatic_enabled = false
	source_suffix = ".gaanimation.json"
	default_path = "res://art/animation/sonic.gaanimation.json"
	resource_note = "Одна транзакция: исходник + nearest-filtered PNG atlas + SpriteFrames (.tres) + AnimatedSprite2D (.tscn)."

func add_toggle(parent: Control) -> void:
	super.add_toggle(parent)
	if automatic_toggle != null:
		automatic_toggle.tooltip_text = "Разрешаю автоматически публиковать текущую анимацию и её Godot-ресурсы в этом проекте после полного preview. Журнал, конфликт и отдельный rollback сохраняются. Это не разрешает передачу пикселей AI/MCP."
