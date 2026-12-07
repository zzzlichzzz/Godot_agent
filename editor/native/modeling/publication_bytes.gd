@tool
extends RefCounted
## Lossless bounded byte presentation; malformed UTF-8 must not emit engine errors.
static func text(raw: PackedByteArray) -> String:
	var index := 0
	while index < raw.size():
		var first := raw[index]
		if first < 128: index += 1; continue
		var count := 2 if first >= 194 and first <= 223 else (3 if first >= 224 and first <= 239 else (4 if first >= 240 and first <= 244 else 0))
		if count == 0 or index+count > raw.size(): return binary(raw)
		for at in range(index+1,index+count):
			if raw[at] < 128 or raw[at] > 191: return binary(raw)
		var second := raw[index+1]
		if (first == 224 and second < 160) or (first == 237 and second >= 160) or (first == 240 and second < 144) or (first == 244 and second >= 144): return binary(raw)
		index += count
	return raw.get_string_from_utf8()

static func binary(raw: PackedByteArray) -> String:
	var shown := mini(raw.size(),64)
	return "Бинарный preimage · %d bytes. Первые %d bytes в HEX; полный размер и SHA256 проверены отдельно.\n%s\n…" % [raw.size(),shown,raw.slice(0,shown).hex_encode()]

static func glb_summary(raw: PackedByteArray) -> String:
	if raw.size() < 20 or raw.slice(0,4).get_string_from_ascii() != "glTF":
		return "GLB structure summary недоступна. Точный размер и SHA256 проверены; это только preview."
	var version := int(raw[4]) | (int(raw[5]) << 8) | (int(raw[6]) << 16) | (int(raw[7]) << 24)
	var declared := int(raw[8]) | (int(raw[9]) << 8) | (int(raw[10]) << 16) | (int(raw[11]) << 24)
	var json_size := int(raw[12]) | (int(raw[13]) << 8) | (int(raw[14]) << 16) | (int(raw[15]) << 24)
	if version != 2 or declared != raw.size() or json_size > raw.size()-20 or raw.slice(16,20).get_string_from_ascii() != "JSON":
		return "GLB header/JSON summary invalid. Запись заблокирована до исправления preview."
	var parsed: Variant = JSON.parse_string(raw.slice(20,20+json_size).get_string_from_utf8().strip_edges())
	if typeof(parsed) != TYPE_DICTIONARY or typeof(parsed.get("asset",{})) != TYPE_DICTIONARY or parsed.asset.get("version","") != "2.0":
		return "GLB JSON summary invalid. Точный размер и SHA256 доступны выше."
	var extras: Dictionary = parsed.get("extras",{})
	var stats: Dictionary = extras.get("gamodel_export",{})
	if stats.is_empty(): return "GLB 2.0 · %d nodes · %d meshes · %d materials · %d animations." % [
		parsed.get("nodes",[]).size(),parsed.get("meshes",[]).size(),parsed.get("materials",[]).size(),parsed.get("animations",[]).size()]
	return "GLB 2.0 bounded summary\nElements: %d · triangles: %d · meshes: %d\nMaterials: %d · embedded PNGs: %d\nRigid clips: %d · tracks: %d · keys: %d\nПолный бинарный preview проверен по размеру/SHA256; здесь показана структура, не HEX." % [
		int(stats.get("elements",0)),int(stats.get("triangles",0)),int(stats.get("meshes",0)),
		int(stats.get("materials",0)),int(stats.get("embedded_pngs",0)),int(stats.get("clips",0)),
		int(stats.get("tracks",0)),int(stats.get("keys",0))]

static func png_texture(raw: PackedByteArray) -> Texture2D:
	if raw.size() < 24 or raw.slice(0,8) != PackedByteArray([137,80,78,71,13,10,26,10]): return null
	var width := (int(raw[16]) << 24) | (int(raw[17]) << 16) | (int(raw[18]) << 8) | int(raw[19])
	var height := (int(raw[20]) << 24) | (int(raw[21]) << 16) | (int(raw[22]) << 8) | int(raw[23])
	if width < 1 or width > 256 or height < 1 or height > 256: return null
	var image := Image.new()
	if image.load_png_from_buffer(raw) != OK: return null
	return ImageTexture.create_from_image(image)
