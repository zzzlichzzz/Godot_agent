@tool
extends "../modeling/publication.gd"
## Same immutable preview/confirm/rollback UI; no second file executor.
func _init() -> void:
	source_suffix = ".gagraphics.json"
	default_path = "res://art/sprite/sprite.gagraphics.json"
	resource_note = "Одна транзакция: слои + PNG + Sprite2D (.tscn) + материал 3D (.tres).\nPNG и ресурсы — экспорт, изменения в них не заменяют редактируемые слои."
