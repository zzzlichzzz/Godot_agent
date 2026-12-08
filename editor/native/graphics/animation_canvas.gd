@tool
extends "canvas.gd"
## Reuse the input primitive; all frame edits still pass through the server.
signal frame_changed(index: int)

var animation_document: Dictionary = {}
var textures: Array[ImageTexture] = []
var composites: Array = []
var current_frame := 0
var onion_skin := false

func display_frames(source: Dictionary, encoded: Array) -> void:
	cancel_gesture()
	animation_document = source.duplicate(true)
	composites = encoded.duplicate()
	textures.clear()
	for raw in composites:
		var image := Image.create_from_data(int(source["width"]), int(source["height"]), false,
			Image.FORMAT_RGBA8, Marshalls.base64_to_raw(str(raw)))
		textures.append(ImageTexture.create_from_image(image))
	select_frame(clampi(current_frame, 0, maxi(0, textures.size() - 1)))

func select_frame(index: int) -> void:
	if textures.is_empty(): return
	cancel_gesture()
	current_frame = clampi(index, 0, textures.size() - 1)
	var frame: Dictionary = animation_document["frames"][current_frame]
	layer_id = frame["image"]["layers"][0]["id"]
	display(frame["image"], str(composites[current_frame]))
	frame_changed.emit(current_frame)
	queue_redraw()

func _draw_underlay(area: Rect2) -> void:
	if not onion_skin or textures.size() < 2: return
	for offset in [-1, 1]:
		var index: int = current_frame + offset
		if index < 0 or index >= textures.size():
			if not animation_document.get("loop", false): continue
			index = posmod(index, textures.size())
		draw_texture_rect(textures[index], area, false,
			Color(1.0, 0.25, 0.3, 0.28) if offset < 0 else Color(0.25, 0.65, 1.0, 0.28))
