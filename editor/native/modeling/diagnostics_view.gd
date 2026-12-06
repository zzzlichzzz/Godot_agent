@tool
extends RefCounted
## Fixed view-only materials. No source/UV edits, project resource loads or culling bypass.
var _materials: Dictionary = {}

func material(mode: String) -> StandardMaterial3D:
	if _materials.has(mode): return _materials[mode]
	var result := StandardMaterial3D.new()
	result.cull_mode = BaseMaterial3D.CULL_BACK
	result.transparency = BaseMaterial3D.TRANSPARENCY_DISABLED
	result.roughness = 1.0
	if mode == "uv_grid":
		result.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		result.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
		result.texture_repeat = true
		var image := Image.create(64,64,false,Image.FORMAT_RGBA8)
		for y in 64:
			for x in 64:
				var color := Color(.16,.22,.29) if (x/8+y/8)%2==0 else Color(.67,.72,.77)
				if x%8==0 or y%8==0: color = Color(.92,.94,.96)
				# U points right (red), V points down (green) in the stored UV tile.
				if y in [7,8,9] and x>=8 and x<=54 or x>=48 and x<=58 and abs(y-8)<=58-x: color=Color(.95,.1,.08)
				if x in [7,8,9] and y>=8 and y<=54 or y>=48 and y<=58 and abs(x-8)<=58-y: color=Color(.1,.9,.2)
				image.set_pixel(x,y,color)
		result.albedo_texture = ImageTexture.create_from_image(image)
	else:
		result.albedo_color = Color(.62,.67,.74,1)
	_materials[mode] = result
	return result
