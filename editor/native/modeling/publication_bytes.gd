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
	return "Бинарный preimage; полные байты в HEX:\n"+raw.hex_encode()

static func png_texture(raw: PackedByteArray) -> Texture2D:
	if raw.size() < 24 or raw.slice(0,8) != PackedByteArray([137,80,78,71,13,10,26,10]): return null
	var width := (int(raw[16]) << 24) | (int(raw[17]) << 16) | (int(raw[18]) << 8) | int(raw[19])
	var height := (int(raw[20]) << 24) | (int(raw[21]) << 16) | (int(raw[22]) << 8) | int(raw[23])
	if width < 1 or width > 256 or height < 1 or height > 256: return null
	var image := Image.new()
	if image.load_png_from_buffer(raw) != OK: return null
	return ImageTexture.create_from_image(image)
