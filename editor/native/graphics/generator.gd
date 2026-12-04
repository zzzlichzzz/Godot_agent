@tool
extends Node
## Native GPU primitive: compile only the server's fixed descriptor, then bake RGBA8.
var descriptors: Dictionary = {}
var rendering := false

func bake(width: int, height: int, recipe: Dictionary) -> Dictionary:
	if rendering or width < 1 or width > 256 or height < 1 or height > 256 or descriptors.is_empty():
		return {"ok":false,"message":"Генератор недоступен или занят."}
	var mode := -1
	for preset in descriptors.get("presets",[]):
		if preset["id"] == recipe.get("preset",""): mode = int(preset["mode"])
	if mode < 0: return {"ok":false,"message":"Неизвестный генератор."}
	rendering = true
	var viewport := SubViewport.new()
	viewport.size = Vector2i(width,height)
	viewport.disable_3d = true
	viewport.transparent_bg = true
	viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	viewport.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	add_child(viewport)
	var shader := Shader.new()
	shader.code = str(descriptors["shader_code"])
	var material := ShaderMaterial.new()
	material.shader = shader
	var params: Dictionary = recipe["params"]
	for key in ["color_a","color_b"]:
		var rgba: Array = params[key]
		material.set_shader_parameter(key,Color8(int(rgba[0]),int(rgba[1]),int(rgba[2]),int(rgba[3])))
	material.set_shader_parameter("mode",mode)
	material.set_shader_parameter("scale",float(params["scale"]))
	material.set_shader_parameter("seed",int(params["seed"]))
	material.set_shader_parameter("pixel_size",Vector2(width,height))
	var surface := ColorRect.new()
	surface.size = Vector2(width,height)
	surface.material = material
	viewport.add_child(surface)
	# Do not wait indefinitely for an idle editor/window to request a draw.
	await get_tree().process_frame
	RenderingServer.force_draw(false)
	await get_tree().process_frame
	RenderingServer.force_draw(false)
	var image := viewport.get_texture().get_image()
	viewport.queue_free()
	rendering = false
	if image == null or image.get_width() != width or image.get_height() != height:
		return {"ok":false,"message":"GPU не вернул полный результат. Рабочие слои не изменены."}
	image.convert(Image.FORMAT_RGBA8)
	return {"ok":true,"image":image,"pixels":Marshalls.raw_to_base64(image.get_data())}
