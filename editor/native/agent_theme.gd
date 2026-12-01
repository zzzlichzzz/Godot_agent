@tool
extends Object

# ---------------------------------------------------------------------------
# Единый источник визуального стиля аддона.
#
# Раньше хелперы чтения темы (_tc/_tf/_tfs/_ti) были скопированы в семь файлов
# карточек, а панель, диалоги и стартовый экран рисовались дефолтными
# контролами с захардкоженными цветами. Теперь цвета, иконки и стили берутся
# отсюда — один источник правды на весь аддон.
#
# Использование из любого скрипта аддона:
#   var T = load("...папка аддона.../agent_theme.gd")
#   T.color("accent")            -> Color из темы редактора (или fallback)
#   T.icon("Script")             -> Texture2D из EditorIcons (или null)
#   panel.add_theme_stylebox_override("panel", T.panel_style("agent"))
#   T.style_button(btn, "success")
#
# ВАЖНО: цвета читаются из темы редактора Godot, поэтому аддон подстраивается
# и под тёмную, и под светлую тему. Fallback-значения совпадают с теми, что
# были в карточках до вынесения, — внешний вид не меняется, если тема недоступна.
# ---------------------------------------------------------------------------

# Цвета и иконки вычисляются один раз для каждого ресурса темы редактора.
static var _colors: Dictionary = {}
static var _icons: Dictionary = {}
static var _faces: Dictionary = {}
static var _palette: Theme

# Семантическое имя -> [имя в теме, тип в теме, запасной цвет].
# "dark_color_*" в светлой теме редактора светлые — отсюда и берётся
# автоматическая подстройка под тему.
const _COLOR_MAP := {
	"accent": ["accent_color", "Editor", Color("#ffd54f")],
	"success": ["success_color", "Editor", Color("#7ddc84")],
	"warning": ["warning_color", "Editor", Color("#ffb74d")],
	"error": ["error_color", "Editor", Color("#f44336")],
	"bg_1": ["dark_color_1", "Editor", Color("#232333")],
	"bg_2": ["dark_color_2", "Editor", Color("#26303d")],
	"bg_3": ["dark_color_3", "Editor", Color("#1f2430")],
	"contrast": ["contrast_color_1", "Editor", Color("#3a4a63")],
	"text": ["font_color", "Label", Color.WHITE],
	"btn_text": ["font_color", "Button", Color.WHITE],
}

# Цвет кода берётся не из Theme, а из настроек редактора кода: в Theme
# "code_font_color" не существует (проверено на 4.6 — has_color вернул false),
# а "font_color"/"CodeEdit" совпадает с обычным текстом, и код переставал
# выделяться. Здесь — настоящий цвет подсветки из темы пользователя.
const _CODE_COLOR_SETTING := "text_editor/theme/highlighting/symbol_color"
const _CODE_COLOR_FALLBACK := Color("#8ab4f8")


static func _editor_theme() -> Theme:
	if Engine.is_editor_hint():
		var current := EditorInterface.get_editor_theme()
		if current != _palette:
			invalidate()
			_palette = current
		return current
	return null


static func invalidate() -> void:
	# Вызывать при смене темы редактора: кэш цветов и иконок сбрасывается,
	# следующий запрос перечитает тему заново.
	_colors.clear()
	_icons.clear()
	_faces.clear()


# --- цвета ---

static func color(key: String) -> Color:
	var th := _editor_theme()
	if _colors.has(key):
		return _colors[key]
	if key == "dim":
		# Подпись остаётся читаемой: это вторичный текст, не отключённая кнопка.
		var secondary := color("text").lerp(color("bg_1"), 0.20)
		_colors[key] = secondary
		return secondary
	if key == "code_text":
		var code := _CODE_COLOR_FALLBACK
		if Engine.is_editor_hint():
			var es := EditorInterface.get_editor_settings()
			if es and es.has_setting(_CODE_COLOR_SETTING):
				code = es.get_setting(_CODE_COLOR_SETTING)
		_colors[key] = code
		return code
	var spec = _COLOR_MAP.get(key)
	if spec == null:
		push_warning("agent_theme: неизвестный цвет " + key)
		return Color.WHITE
	var result: Color = spec[2]
	if th and th.has_color(spec[0], spec[1]):
		result = th.get_color(spec[0], spec[1])
	_colors[key] = result
	return result


static func alpha(key: String, a: float) -> Color:
	var c := color(key)
	return Color(c.r, c.g, c.b, a)


static func hex(key: String) -> String:
	# Для BBCode-тегов [color=#...]: нужен цвет без альфы.
	return color(key).to_html(false)


# --- иконки и шрифты редактора ---

static func icon(icon_name: StringName) -> Texture2D:
	var th := _editor_theme()
	if _icons.has(icon_name):
		return _icons[icon_name]
	var result: Texture2D = null
	if th and th.has_icon(icon_name, "EditorIcons"):
		result = th.get_icon(icon_name, "EditorIcons")
	_icons[icon_name] = result
	return result


static func first_icon(names: Array) -> Texture2D:
	# Имена иконок между версиями Godot меняются — берём первую доступную.
	for n in names:
		var tex := icon(StringName(str(n)))
		if tex != null:
			return tex
	return null


static func mono_font() -> Font:
	var th := _editor_theme()
	if th and th.has_font("font", "CodeEdit"):
		return th.get_font("font", "CodeEdit")
	return null


static func font_size(theme_type: String, fallback: int) -> int:
	# ВНИМАНИЕ: тема редактора отвечает на has_font_size() для ЛЮБОГО типа
	# (проверено на 4.6: даже для несуществующего вернётся размер по умолчанию),
	# поэтому fallback срабатывает только когда темы нет вообще — вне редактора.
	# Размер кода и текста в теме редактора совпадают; так же вело себя
	# прежнее _tfs() в карточках, поэтому внешний вид не меняется.
	var th := _editor_theme()
	if th and th.has_font_size("font_size", theme_type):
		return th.get_font_size("font_size", theme_type)
	return fallback


# --- панели ---

static func is_edited_scene(node: Node) -> bool:
	# true, когда узел принадлежит сцене, открытой во вкладке редактора.
	#
	# Зачем: карточки помечены @tool, поэтому их _ready() выполняется и в
	# редакторе. Если при этом присвоить иконки/шрифты из темы, Godot запечёт
	# их в .tscn при сохранении сцены — AgentMessageCard.tscn так вырос с
	# 4 КБ до 3 МБ (встроенные FontFile и DPITexture). В режиме
	# редактирования оформление не применяем: в доке плагина карточки
	# создаются кодом и под это условие не попадают.
	if not Engine.is_editor_hint():
		return false
	var tree := node.get_tree()
	if tree == null:
		return false
	var root := tree.edited_scene_root
	if root == null:
		return false
	return node == root or root.is_ancestor_of(node)


static func make_panel_style(bg: Color, border: Color, radius: int, margin_h: int, margin_v: int) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = bg
	if border.a > 0.0:
		style.border_color = border
		style.set_border_width_all(1)
	style.set_corner_radius_all(radius)
	# PanelContainer не понимает margin-константы (они есть только у
	# MarginContainer) — внутренние отступы задаёт сам StyleBox.
	style.content_margin_left = margin_h
	style.content_margin_right = margin_h
	style.content_margin_top = margin_v
	style.content_margin_bottom = margin_v
	return style


static func px(value: int) -> int:
	return roundi(value * EditorInterface.get_editor_scale()) if Engine.is_editor_hint() else value


static func panel_style(variant: String) -> StyleBoxFlat:
	# Обычные записи спокойные; цветная полоса отмечает только особое состояние.
	var surface := color("bg_1")
	var rail := Color.TRANSPARENT
	var inset := Vector2i(10, 7)
	match variant:
		"workspace":
			surface = color("bg_2").lerp(color("accent"), 0.13)
			inset = Vector2i(12, 8)
		"agent":
			surface = color("bg_1").lerp(color("text"), 0.035)
			inset = Vector2i(10, 9)
		"user":
			surface = surface.lerp(color("accent"), 0.16)
		"hint":
			rail = color("warning")
		"error":
			rail = color("error")
		"code", "code_plain", "sunken", "tool":
			surface = color("bg_2")
			inset = Vector2i(8, 5)
		"status":
			inset = Vector2i.ZERO
	var style := make_panel_style(surface, Color.TRANSPARENT, px(3), px(inset.x), px(inset.y))
	if variant == "agent":
		style.set_corner_radius_all(px(6))
	elif variant == "user":
		style.set_corner_radius_all(px(9))
		style.corner_radius_top_right = px(2)
	if rail.a > 0:
		style.border_color = rail
		style.border_width_left = maxi(1, px(2))
	return style


static func badge_style(tone: String) -> StyleBoxFlat:
	# Слабая заливка разделяет пометки, не перетягивая внимание с имени провайдера.
	var c := tone_color(tone)
	return make_panel_style(
		Color(c.r, c.g, c.b, 0.16), Color(c.r, c.g, c.b, 0.45), 4, 6, 1)


# --- кнопки ---

static func tone_color(tone: String) -> Color:
	match tone:
		"success":
			return color("success")
		"error":
			return color("error")
		"warning":
			return color("warning")
		"accent":
			return color("accent")
		"dim":
			return color("dim")
		_:
			return color("btn_text")


static func style_button(btn: Button, tone: String = "neutral", flat: bool = true) -> void:
	if btn == null:
		return
	var c := tone_color(tone)
	btn.flat = flat
	btn.add_theme_color_override("font_color", c)
	btn.add_theme_color_override("font_hover_color", color("text"))
	btn.add_theme_color_override("font_pressed_color", c)
	btn.add_theme_color_override("icon_normal_color", c)
	btn.add_theme_color_override("icon_hover_color", color("accent"))


static func style_icon_button(btn: Button, icon_names: Array, fallback_text: String, tone: String = "dim") -> void:
	# Кнопка-иконка: если иконки редактора нет (старая версия Godot),
	# честно показываем текстовый запасной вариант, а не пустой квадрат.
	if btn == null:
		return
	var tex := first_icon(icon_names)
	if tex != null:
		btn.icon = tex
		btn.text = ""
	else:
		btn.icon = null
		btn.text = fallback_text
	style_button(btn, tone)


static func style_dialog(dialog: AcceptDialog, body: Control = null) -> void:
	# Оформление только: тип окна, эксклюзивность и подтверждения не меняются.
	style_button(dialog.get_ok_button(), "accent" if dialog is ConfirmationDialog else "neutral", false)
	if dialog is ConfirmationDialog:
		style_button(dialog.get_cancel_button(), "neutral", false)
	if body == null:
		dialog.dialog_autowrap = true
		dialog.get_label().add_theme_stylebox_override("normal", panel_style("agent"))
	else:
		var surface := PanelContainer.new()
		surface.name = "AgentDialogSurface"
		surface.add_theme_stylebox_override("panel", panel_style("agent"))
		surface.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		if body is BoxContainer:
			body.add_theme_constant_override("separation", px(8))
		surface.add_child(body)
		dialog.add_child(surface)


# --- поля ввода ---

static func style_input(ctrl: Control) -> void:
	# Поля наследуют normal/focus/read_only, каретку и выделение от редактора.
	# Удаляем и старые локальные переопределения у уже созданного поля.
	if ctrl:
		for key in [&"normal", &"focus"]:
			ctrl.remove_theme_stylebox_override(key)
		for key in [&"font_color", &"font_placeholder_color", &"caret_color", &"selection_color"]:
			ctrl.remove_theme_color_override(key)
		if ctrl is TextEdit:
			var writing_surface := make_panel_style(color("bg_2"), alpha("text", 0.18), px(5), px(9), px(7))
			ctrl.add_theme_stylebox_override("normal", writing_surface)
			var fit := fit_input_hint.bind(ctrl)
			for changed in [ctrl.resized, ctrl.theme_changed]:
				if not changed.is_connected(fit):
					changed.connect(fit, CONNECT_DEFERRED)
			fit.call_deferred()


static func fit_input_hint(ctrl: TextEdit) -> void:
	if not is_instance_valid(ctrl) or not ctrl.is_inside_tree() or ctrl.placeholder_text.is_empty():
		return
	var composer := ctrl.get_parent() as BoxContainer
	if composer and composer.get_class() == "BoxContainer" and composer.has_node("SendButton"):
		var row_minimum := float(px(200))
		for sibling in composer.get_children():
			if sibling != ctrl and sibling is Control and sibling.visible:
				row_minimum += sibling.get_combined_minimum_size().x + composer.get_theme_constant("separation")
		composer.vertical = composer.size.x < row_minimum
	var inset := ctrl.get_theme_stylebox("normal").get_minimum_size()
	# Reserve the scrollbar gutter too: fitting must not toggle wrapping on/off.
	var width := floorf(ctrl.size.x - inset.x - ctrl.get_v_scroll_bar().get_combined_minimum_size().x)
	width -= ctrl.get_theme_constant("wrap_offset")
	if width <= 1:
		return
	var paragraph := TextParagraph.new()
	paragraph.width = width
	paragraph.break_flags = TextServer.BREAK_MANDATORY | TextServer.BREAK_WORD_BOUND | TextServer.BREAK_ADAPTIVE
	paragraph.add_string(ctrl.placeholder_text, ctrl.get_theme_font("font"), ctrl.get_theme_font_size("font_size"))
	var line_height := float(ctrl.get_line_height())
	for line in paragraph.get_line_count():
		line_height = maxf(line_height, ceilf(paragraph.get_line_size(line).y) + ctrl.get_theme_constant("line_spacing"))
	var height := maxf(px(60), paragraph.get_line_count() * line_height + inset.y)
	if not is_equal_approx(ctrl.custom_minimum_size.y, height):
		ctrl.custom_minimum_size.y = height


# --- текстовые блоки ---

static func _emphasis(base: Font, bold: bool, italic: bool) -> Font:
	var key := [base, bold, italic]
	if not _faces.has(key):
		var face := FontVariation.new()
		face.base_font = base
		if bold:
			var weight := TextServerManager.get_primary_interface().name_to_tag("wght")
			if base.get_supported_variation_list().has(weight):
				face.variation_opentype = {weight: 730}
			else:
				face.variation_embolden = 0.8
		if italic:
			face.variation_transform = Transform2D(Vector2.RIGHT, Vector2(-0.2, 1), Vector2.ZERO)
		_faces[key] = face
	return _faces[key]


static func answer_markup(text: String, body_size: int) -> String:
	# Translate only the known presentation tags from the site/API extractors. Literal brackets are escaped.
	return text.replace("[b][font_size=20]", "[b][font_size=%d]" % roundi(body_size * 1.25)) \
		.replace("[bgcolor=#1f2430][color=#8ab4f8]", "[bgcolor=#%s][color=#%s]" % [hex("bg_2"), hex("text")]) \
		.replace("[bgcolor=#2b2b2b][code]", "[bgcolor=#%s][code]" % hex("bg_2"))


static func style_rich_text(rt: RichTextLabel, mono: bool = false) -> void:
	# Без fit_content RichTextLabel внутри контейнера получает нулевую высоту
	# и текст просто не виден — это уже ловилось при первой сборке карточек.
	if rt == null:
		return
	rt.fit_content = true
	rt.scroll_active = false
	rt.bbcode_enabled = true
	rt.selection_enabled = true
	rt.context_menu_enabled = true
	# Фон уже рисует карточка. Обычный текст не должен выглядеть как поле ввода.
	rt.add_theme_stylebox_override("normal", StyleBoxEmpty.new())
	rt.add_theme_color_override("default_color", color("text"))
	rt.add_theme_color_override("selection_color", color("accent"))
	var base := rt.get_theme_font("font", "Label")
	var body_size := rt.get_theme_font_size("font_size", "Label")
	if not mono:
		rt.add_theme_font_override("normal_font", base)
		rt.add_theme_font_override("bold_font", _emphasis(base, true, false))
		rt.add_theme_font_override("italics_font", _emphasis(base, false, true))
		rt.add_theme_font_override("bold_italics_font", _emphasis(base, true, true))
		for key in [&"normal_font_size", &"bold_font_size", &"italics_font_size", &"bold_italics_font_size"]:
			rt.add_theme_font_size_override(key, body_size)
	var mono_f := mono_font()
	if mono_f != null:
		rt.add_theme_font_override("mono_font", mono_f)
		if mono:
			rt.add_theme_font_override("normal_font", mono_f)
	var code_size := font_size("CodeEdit", 13)
	rt.add_theme_font_size_override("mono_font_size", code_size)
	if mono:
		rt.add_theme_font_size_override("normal_font_size", code_size)


static func escape_bbcode(text: String) -> String:
	# Одна реализация вместо пяти копий по файлам аддона.
	var result := ""
	for i in range(text.length()):
		var c := text[i]
		if c == "[":
			result += "[lb]"
		elif c == "]":
			result += "[rb]"
		else:
			result += c
	return result
