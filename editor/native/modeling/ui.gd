@tool
extends RefCounted
## Modeling presentation primitives; the agent theme remains the visual authority.
const T = preload("../agent_theme.gd")

static func panel(parent: Node, variant: String = "agent") -> PanelContainer:
	var surface := PanelContainer.new()
	surface.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	surface.add_theme_stylebox_override("panel", T.panel_style(variant))
	parent.add_child(surface)
	return surface

static func column(parent: Node, separation: int = 8) -> VBoxContainer:
	var box := VBoxContainer.new()
	box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	box.add_theme_constant_override("separation", T.px(separation))
	parent.add_child(box)
	return box

static func flow(parent: Node) -> HFlowContainer:
	var line := HFlowContainer.new()
	line.add_theme_constant_override("h_separation", T.px(6))
	line.add_theme_constant_override("v_separation", T.px(4))
	parent.add_child(line)
	return line

static func label(parent: Node, text: String, dim: bool = false) -> Label:
	var caption := Label.new()
	caption.text = text
	caption.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	caption.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	if dim: caption.add_theme_color_override("font_color", T.color("dim"))
	parent.add_child(caption)
	return caption

static func button(parent: Node, text: String, callback: Callable, tone: String = "neutral") -> Button:
	var control := Button.new()
	control.text = text
	control.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	T.style_button(control, tone)
	control.pressed.connect(callback)
	parent.add_child(control)
	return control

static func icon_button(parent: Node, title: String, icons: Array, callback: Callable) -> Button:
	var control := button(parent, title, callback)
	control.tooltip_text = title
	control.custom_minimum_size = Vector2(T.px(28), T.px(28))
	T.style_icon_button(control, icons, title)
	return control

static func menu(parent: Node, title: String, entries: Array) -> MenuButton:
	var control := MenuButton.new()
	control.text = title
	T.style_button(control)
	parent.add_child(control)
	var popup := control.get_popup()
	var callbacks: Dictionary = {}
	for index in entries.size():
		var entry: Array = entries[index]
		if entry.is_empty():
			popup.add_separator()
			continue
		var icon := T.icon(entry[2]) if entry.size() > 2 else null
		if icon: popup.add_icon_item(icon, entry[0], index)
		else: popup.add_item(entry[0], index)
		callbacks[index] = entry[1]
	popup.id_pressed.connect(func(id):
		if callbacks.has(id): callbacks[id].call())
	return control

static func number(parent: Node, value: float, minimum: float = -1000000,
		maximum: float = 1000000, step: float = 0.001) -> SpinBox:
	var spin := SpinBox.new()
	spin.min_value = minimum
	spin.max_value = maximum
	spin.step = step
	spin.value = value
	spin.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	# Keep ordinary signed decimals readable; narrow XYZ groups stack instead.
	spin.get_line_edit().add_theme_constant_override("minimum_character_width", 4)
	spin.get_line_edit().expand_to_text_length = false
	T.style_input(spin.get_line_edit())
	parent.add_child(spin)
	return spin

static func choice(parent: Node, options: Array) -> OptionButton:
	var select := OptionButton.new()
	select.fit_to_longest_item = false
	select.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	select.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	for option in options: select.add_item(str(option))
	parent.add_child(select)
	return select

static func popup(dialog: Window, preferred: Vector2i) -> void:
	var available := dialog.get_parent().get_window().size - Vector2i(T.px(40), T.px(64))
	dialog.popup_centered(Vector2i(mini(T.px(preferred.x), maxi(1, available.x)),
		mini(T.px(preferred.y), maxi(1, available.y))))

static func style_dialog(dialog: AcceptDialog, body: Control = null) -> void:
	if body == null:
		T.style_dialog(dialog)
		return
	# Wrapped labels must not dictate an unbounded popup height during first layout.
	var scroll := ScrollContainer.new()
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.add_child(body)
	T.style_dialog(dialog,scroll)
