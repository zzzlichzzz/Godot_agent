extends RefCounted

const ExactBinary64 = preload("json_exact_binary64.gd")
## JSON.parse validates the document; this bounded second pass restores exact numbers.
const MAX_DEPTH := 256
const MAX_NUMBER_CHARS := 4096

static func parse(text: String) -> Variant:
	# Keep the engine's strict JSON syntax checks and last-key-wins object semantics.
	var parser := JSON.new()
	if parser.parse(text) != OK:
		return null
	var state := {"text": text, "index": 0, "ok": true}
	var patch = _value_patch(state, 0)
	_skip_space(state)
	if not state.ok or state.index != text.length():
		return null
	return parser.data if patch == null else _apply_patch(parser.data, patch)

static func _skip_space(state: Dictionary) -> void:
	var text: String = state.text
	while state.index < text.length() and text.unicode_at(state.index) in [9, 10, 13, 32]:
		state.index += 1

static func _value_patch(state: Dictionary, depth: int):
	if depth > MAX_DEPTH:
		state.ok = false
		return null
	_skip_space(state)
	var text: String = state.text
	if state.index >= text.length():
		state.ok = false
		return null
	var code := text.unicode_at(state.index)
	if code == 34:
		_read_string(state, false)
		return null
	if code == 123:
		return _object_patch(state, depth)
	if code == 91:
		return _array_patch(state, depth)
	if code == 116 and _literal(state, "true"):
		return null
	if code == 102 and _literal(state, "false"):
		return null
	if code == 110 and _literal(state, "null"):
		return null
	if code == 45 or (code >= 48 and code <= 57):
		var start: int = state.index
		_read_number(state)
		if not state.ok:
			return null
		var result := _exact_number(text.substr(start, state.index - start))
		if not result.ok:
			state.ok = false
			return null
		return {"kind":"number", "value":result.value}
	state.ok = false
	return null

static func _literal(state: Dictionary, value: String) -> bool:
	var text: String = state.text
	if text.substr(state.index, value.length()) != value:
		state.ok = false
		return false
	state.index += value.length()
	return true

static func _read_string(state: Dictionary, decode: bool) -> String:
	var text: String = state.text
	var start: int = state.index
	state.index += 1
	while state.index < text.length():
		var code := text.unicode_at(state.index)
		if code == 92:
			state.index += 2
			continue
		if code == 34:
			state.index += 1
			if not decode:
				return ""
			var value = JSON.parse_string(text.substr(start, state.index - start))
			if not value is String:
				state.ok = false
			return value
		state.index += 1
	state.ok = false
	return ""

static func _object_patch(state: Dictionary, depth: int):
	var text: String = state.text
	state.index += 1
	var items := {}
	_skip_space(state)
	if state.index < text.length() and text.unicode_at(state.index) == 125:
		state.index += 1
		return null
	while state.ok and state.index < text.length():
		_skip_space(state)
		if state.index >= text.length() or text.unicode_at(state.index) != 34:
			state.ok = false
			break
		var key := _read_string(state, true)
		_skip_space(state)
		if state.index >= text.length() or text.unicode_at(state.index) != 58:
			state.ok = false
			break
		state.index += 1
		var value_patch = _value_patch(state, depth + 1)
		# Sparse patches follow decoded keys; a duplicate's last value wins.
		if value_patch == null:
			items.erase(key)
		else:
			items[key] = value_patch
		_skip_space(state)
		if state.index >= text.length():
			state.ok = false
			break
		var delimiter := text.unicode_at(state.index)
		state.index += 1
		if delimiter == 125:
			break
		if delimiter != 44:
			state.ok = false
			break
	return {"kind":"object", "items":items} if not items.is_empty() else null

static func _array_patch(state: Dictionary, depth: int):
	var text: String = state.text
	state.index += 1
	var items := {}
	var index := 0
	_skip_space(state)
	if state.index < text.length() and text.unicode_at(state.index) == 93:
		state.index += 1
		return null
	while state.ok and state.index < text.length():
		var value_patch = _value_patch(state, depth + 1)
		if value_patch != null:
			items[index] = value_patch
		index += 1
		_skip_space(state)
		if state.index >= text.length():
			state.ok = false
			break
		var delimiter := text.unicode_at(state.index)
		state.index += 1
		if delimiter == 93:
			break
		if delimiter != 44:
			state.ok = false
			break
	return {"kind":"array", "items":items} if not items.is_empty() else null

static func _read_number(state: Dictionary) -> void:
	var text: String = state.text
	var start: int = state.index
	while state.index < text.length():
		var code := text.unicode_at(state.index)
		if (code >= 48 and code <= 57) or code in [45, 43, 46, 69, 101]:
			state.index += 1
		else:
			break
	if state.index - start > MAX_NUMBER_CHARS:
		state.ok = false

static func _apply_patch(value, patch):
	if patch == null:
		return value
	match patch.kind:
		"number":
			return patch.value
		"array":
			if not value is Array:
				return value
			var result: Array = value
			for i in patch.items:
				if i >= 0 and i < result.size():
					result[i] = _apply_patch(result[i], patch.items[i])
			return result
		"object":
			if not value is Dictionary:
				return value
			var result: Dictionary = value
			for key in patch.items:
				if patch.items[key] != null and result.has(key):
					result[key] = _apply_patch(result[key], patch.items[key])
			return result
	return value

static func _exact_number(token: String) -> Dictionary:
	return ExactBinary64.parse(token)
