@tool
extends RefCounted
const Ui = preload("../modeling/ui.gd")
const T = preload("../agent_theme.gd")
var sidebar: Control
var screen: Control
var _wide_sidebar := true
var _narrow_sidebar := false

func reflow() -> void:
	var narrow := screen.size.x < T.px(640)
	sidebar.visible = _narrow_sidebar if narrow else _wide_sidebar
	screen.canvas.visible = not (narrow and sidebar.visible)

func toggle_sidebar() -> void:
	if screen.size.x < T.px(640): _narrow_sidebar = not _narrow_sidebar
	else: _wide_sidebar = not _wide_sidebar
	reflow()

func build(host: Control) -> void:
	screen = host
	var top := Ui.column(Ui.panel(host,"workspace"),6)
	var menus := Ui.flow(top)
	Ui.menu(menus,"Рисунок",[
		["Новый…",host.actions.new_dialog,"New"],
		["Открыть исходник…",host.publication.choose_open,"Load"],
		["Импорт PNG…",host.actions.import_dialog,"ImageTexture"],
		["Сохранить и экспортировать…",host.publication.choose_save,"Save"],
		["Записи / файловый откат…",host.publication.show_records,"History"],
		[],["Подключение / восстановление…",host.actions.connection_dialog,"Reload"],
		["Закрыть рисунок…",host.actions.close_dialog,"Close"]])
	Ui.menu(menus,"Правка",[
		["Отменить",func(): host.history("undo"),"Undo"],["Повторить",func(): host.history("redo"),"Redo"],[],
		["Копировать",func(): host.canvas.copy_selection(),"ActionCopy"],
		["Вставить",func(): host.canvas.paste_selection(),"ActionPaste"],
		["Очистить выделение",func(): host.canvas.selection_op("clear"),"Clear"],
		["Отразить X",func(): host.canvas.selection_op("flip","x")],
		["Отразить Y",func(): host.canvas.selection_op("flip","y")],
		["Обрезать по выделению",func(): host.canvas.selection_op("crop")],
		["Размер холста…",host.actions.resize_dialog]])
	Ui.button(menus,"Шейдер → слой…",host.actions.generator_dialog,"primary")
	Ui.button(menus,"Свойства / слои",toggle_sidebar)
	Ui.button(menus,"На модель…",func(): host.texture_requested.emit())
	Ui.menu(menus,"AI / MCP",[
		["Нарисовать по этапам…",host.ai.open,"Script"],
		["Остановить AI",host.ai.stop,"Stop"],[],
		["Разрешить MCP-рисование…",host.mcp.open],
		["Отозвать MCP-пиксели",host.mcp.revoke]])
	host.publication.add_toggle(menus)
	var tools := Ui.flow(top)
	var tool_names := ["paint","erase","fill","rectangle","ellipse","select","pick","line"]
	var choice := Ui.choice(tools,["Карандаш · B","Ластик · E","Заливка · G","Прямоугольник","Эллипс","Выделение","Пипетка · I","Линия · L"])
	choice.custom_minimum_size.x = T.px(155)
	choice.size_flags_horizontal = Control.SIZE_FILL
	choice.item_selected.connect(func(index): host.canvas.cancel_gesture(); host.canvas.tool = tool_names[index])
	host.color = ColorPickerButton.new(); host.color.color = Color(0.95,0.55,0.28,1)
	host.color.custom_minimum_size = Vector2(T.px(50),T.px(28)); tools.add_child(host.color)
	host.color.color_changed.connect(func(value): host.canvas.ink = value)
	var brush := Ui.number(tools,1,1,16,1); brush.tooltip_text = "Размер кисти в пикселях"
	brush.size_flags_horizontal = Control.SIZE_FILL
	brush.value_changed.connect(func(value): host.canvas.brush_size = int(value))
	var filled := CheckBox.new(); filled.text = "Заполнить"; tools.add_child(filled)
	filled.toggled.connect(func(value): host.canvas.filled = value)
	Ui.button(tools,"Вписать",func(): host.canvas.fit())
	var grid := CheckBox.new(); grid.text = "Сетка"; grid.button_pressed = true; tools.add_child(grid)
	grid.toggled.connect(func(value): host.canvas.grid = value; host.canvas.queue_redraw())
	var tiles := CheckBox.new(); tiles.text = "Повтор 3×3"; tools.add_child(tiles)
	tiles.toggled.connect(func(value): host.canvas.tile_preview = value; host.canvas.queue_redraw())
	var split := HSplitContainer.new(); split.size_flags_vertical = Control.SIZE_EXPAND_FILL; host.add_child(split)
	host.canvas = preload("canvas.gd").new(); split.add_child(host.canvas)
	host.canvas.tool_changed.connect(func(value): choice.select(tool_names.find(value)))
	host.canvas.history_requested.connect(host.history)
	var scroll := ScrollContainer.new(); scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.custom_minimum_size.x = T.px(240); split.add_child(scroll); sidebar = scroll
	var box := Ui.column(Ui.panel(scroll),8)
	Ui.label(box,"Слои · сверху вниз")
	host.layers = ItemList.new(); host.layers.custom_minimum_size.y = T.px(140)
	host.layers.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	box.add_child(host.layers); host.layers.item_selected.connect(host.select_layer)
	var bar := Ui.flow(box)
	Ui.button(bar,"+",func(): host.actions.layer_action("layer_add"))
	Ui.button(bar,"Копия",func(): host.actions.layer_action("layer_duplicate"))
	Ui.button(bar,"↑",func(): host.actions.move_layer(1)); Ui.button(bar,"↓",func(): host.actions.move_layer(-1))
	Ui.button(bar,"−",func(): host.actions.layer_action("layer_delete"))
	host.layer_name = LineEdit.new(); T.style_input(host.layer_name); box.add_child(host.layer_name)
	host.layer_visible = CheckBox.new(); host.layer_visible.text = "Слой видим"; box.add_child(host.layer_visible)
	Ui.label(box,"Непрозрачность · 0…255",true)
	host.opacity = Ui.number(box,255,0,255,1)
	Ui.button(box,"Применить свойства",func(): host.edit([{"op":"layer_set","layer":host._layer,"changes":{"name":host.layer_name.text,"visible":host.layer_visible.button_pressed,"opacity":int(host.opacity.value)}}]))
	Ui.button(box,"Растрировать шейдерный слой…",host.actions.rasterize_dialog)
	Ui.button(box,"Настроить генератор слоя…",func(): host.actions.generator_dialog(true))
	Ui.label(box,"Палитра")
	host.palette = Ui.flow(box)
	Ui.button(box,"Добавить текущий цвет",func(): host.actions.add_color())
	Ui.button(box,"Изменить палитру…",host.actions.palette_dialog)
	Ui.label(box,"Предпросмотр спрайта",true)
	host.mini_preview = TextureRect.new(); host.mini_preview.custom_minimum_size = Vector2(T.px(128),T.px(128))
	host.mini_preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	host.mini_preview.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	host.mini_preview.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST; box.add_child(host.mini_preview)
	Ui.label(box,"Колесо: масштаб\nСКМ: перемещение\nF: вписать · Ctrl+C/V\nШейдер хранится вместе с принятым результатом. Для кисти сначала растрируйте его.",true)
	host.status = Ui.label(Ui.panel(host,"hint"),"Создайте рисунок или откройте .gagraphics.json. Подходят спрайты, тайлы, фоны и текстуры 3D.",true)
	# Cursor feedback must never resize the drawing surface during a gesture.
	host.status.autowrap_mode = TextServer.AUTOWRAP_OFF
	host.status.clip_text = true
	host.status.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	host.resized.connect(reflow)
	Callable(reflow).call_deferred()
