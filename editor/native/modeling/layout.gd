@tool
extends RefCounted
## Native layout only. Commands and authority remain on the workspace/server.
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")
var workspace: Control
var _parts: PanelContainer
var _properties: PanelContainer
var _parts_toggle: Button
var _properties_toggle: Button
var _parts_wanted := true
var _properties_wanted := true
var _priority := "properties"
var _connection: AcceptDialog
var _view_box: VBoxContainer
var _compact_panel := ""
var _uv_legend: Label

func build(screen: Control) -> void:
	workspace = screen
	workspace.add_theme_constant_override("separation", T.px(6))
	_header()
	_toolbar()
	_body()
	_connection_dialog()
	var footer := Ui.panel(workspace, "sunken")
	workspace.status = Ui.label(footer,
		"Создайте модель или откройте черновик через меню «Модель». Для редактирования нужен локальный сервер.", true)
	workspace.status.name = "ModelingStatus"
	workspace.resized.connect(_fit, CONNECT_DEFERRED)
	_fit.call_deferred()

func _header() -> void:
	var line := Ui.flow(Ui.panel(workspace, "workspace"))
	var title := Label.new()
	title.text = "Моделирование"
	title.add_theme_font_size_override("font_size", T.font_size("Label", 14) + T.px(2))
	line.add_child(title)
	Ui.menu(line, "Модель", [
		["Новая модель", workspace._new, "New"],
		["Открыть исходник…", workspace.publication.choose_open, "Load"],
		["Сохранить / экспорт…", workspace.publication.choose_save, "Save"], [],
		["Подключение и черновики…", _show_connection, "Reload"],
		["Проверка геометрии / ремонт…", workspace.safety.open, "MeshInstance3D"],
		["Записи / откат…", workspace.publication.show_records, "History"], [],
		["Закрыть модель…", workspace._close, "Close"]])
	Ui.menu(line, "ИИ / MCP", [
		["Создать / доработать с ИИ…", workspace.ai.ask, "Script"],
		["AI-черновики…", workspace.ai.recover, "History"],
		["Остановить ИИ", workspace.ai.stop, "Stop"], [],
		["Контекст для MCP…", workspace.mcp.open, "ExternalLink"],
		["Отозвать MCP", workspace.mcp.revoke, "Close"]])
	Ui.button(line, "Создать с ИИ", workspace.ai.ask, "accent")
	workspace.consent.add_toggle(line)
	workspace.publication.add_toggle(line)
	workspace.consent.toggle.add_theme_color_override("font_color", T.color("dim"))

func _toolbar() -> void:
	var line := Ui.flow(Ui.panel(workspace, "sunken"))
	Ui.menu(line, "Добавить", [
		["Параллелепипед", func(): workspace.edit([{"op":"add","type":"box"}]), "CSGBox3D"],
		["Цилиндр", func(): workspace.edit([{"op":"add","type":"cylinder"}]), "CSGCylinder3D"],
		["Группа", workspace._group, "Folder"]])
	Ui.menu(line, "Правка", [
		["Дублировать", func(): workspace._for_selection("duplicate"), "Duplicate"],
		["Сгруппировать", workspace._group, "Folder"],
		["Разгруппировать", func(): workspace._for_selection("ungroup")], [],
		["Симметрия…", func(): _operation("mirror")],
		["Выровнять…", func(): _operation("align")],
		["Повторить…", func(): _operation("repeat")], [],
		["Удалить", func(): workspace._for_selection("delete"), "Remove"]])
	Ui.icon_button(line, "Отменить", ["UndoRedo", "Undo"], func(): workspace._history("undo"))
	Ui.icon_button(line, "Повторить отменённое", ["Redo"], func(): workspace._history("redo"))
	var modes := ButtonGroup.new()
	for kind in ["translate", "rotate", "scale"]:
		var captions := {"translate":"Перемещение", "rotate":"Поворот", "scale":"Масштаб"}
		var icons := {"translate":"ToolMove", "rotate":"ToolRotate", "scale":"ToolScale"}
		var button := Ui.icon_button(line, captions[kind], [icons[kind]],
			func(): workspace.viewport.gizmo.mode = kind)
		button.toggle_mode = true
		button.button_group = modes
		button.button_pressed = kind == "translate"
	var projection := Ui.choice(line, ["Перспектива", "Изометрия", "Спереди", "Сбоку", "Сверху"])
	projection.size_flags_horizontal = Control.SIZE_FILL
	projection.custom_minimum_size.x = T.px(130)
	projection.tooltip_text = "Вид камеры"
	projection.item_selected.connect(func(index): workspace.viewport.projection(projection.get_item_text(index)))
	Ui.icon_button(line, "Показать всё", ["ZoomMore", "CenterView"],
		func(): workspace.viewport.fit(workspace._state.get("summary", {}).get("bounds")))
	Ui.icon_button(line, "Фокус выделения", ["CenterView"], workspace._focus)
	Ui.menu(line,"Грани",[
		["Спереди −Z",func(): workspace.viewport.face_view("front/-Z")],
		["Сзади +Z",func(): workspace.viewport.face_view("back/+Z")],
		["Слева −X",func(): workspace.viewport.face_view("left/-X")],
		["Справа +X",func(): workspace.viewport.face_view("right/+X")],
		["Сверху +Y",func(): workspace.viewport.face_view("top/+Y")],
		["Снизу −Y",func(): workspace.viewport.face_view("bottom/-Y")]])
	var display := Ui.choice(line,["Материалы","Непрозрачный","UV-сетка"])
	display.name = "ModelingDisplayMode"
	display.tooltip_text = "Только просмотр. UV-сетка: один тайл 0…1 UV; красная стрелка U, зелёная V. Сетка не меняет PNG или модель. Грани камеры — мировые оси; диагностические метки — локальные оси детали."
	display.item_selected.connect(func(index):
		workspace.viewport.diagnostic_mode(["materials","opaque","uv_grid"][index])
		_uv_legend.visible = index==2)
	_parts_toggle = Ui.button(line, "Детали", func(): _toggle("parts"))
	_parts_toggle.toggle_mode = true
	_properties_toggle = Ui.button(line, "Свойства", func(): _toggle("properties"))
	_properties_toggle.toggle_mode = true

func _operation(kind: String) -> void:
	workspace.actions.show_form(kind, workspace._selection, workspace._elements)

func _body() -> void:
	var split := HSplitContainer.new()
	split.size_flags_vertical = Control.SIZE_EXPAND_FILL
	workspace.add_child(split)
	_parts = Ui.panel(split)
	_parts.size_flags_horizontal = Control.SIZE_FILL
	_parts.custom_minimum_size.x = T.px(186)
	var parts_box := Ui.column(_parts)
	Ui.label(parts_box, "Детали", true)
	var tree := Tree.new()
	workspace.tree = tree
	tree.size_flags_vertical = Control.SIZE_EXPAND_FILL
	tree.columns = 3
	tree.hide_root = true
	tree.select_mode = Tree.SELECT_MULTI
	tree.set_column_title(0, "Имя")
	tree.set_column_title(1, "Вид.")
	tree.set_column_title(2, "Замок")
	# The surrounding caption labels this tree; checkboxes need no wide text headers.
	tree.column_titles_visible = false
	tree.set_column_expand(0, true)
	tree.set_column_clip_content(0, true)
	for column in [1,2]:
		tree.set_column_expand(column, false)
		tree.set_column_custom_minimum_width(column, T.px(24))
	parts_box.add_child(tree)
	tree.multi_selected.connect(func(_item,_column,_selected): workspace._tree_selection())
	tree.item_edited.connect(workspace._tree_edit)
	var right := HSplitContainer.new()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	split.add_child(right)
	var view_box := Ui.column(right, 4)
	_view_box = view_box
	view_box.size_flags_vertical = Control.SIZE_EXPAND_FILL
	workspace.viewport = load(workspace._directory.path_join("viewport.gd")).new()
	view_box.add_child(workspace.viewport)
	workspace.viewport.selected.connect(workspace._viewport_selection)
	workspace.viewport.transformed.connect(workspace._gizmo_commit)
	_uv_legend = Ui.label(view_box,"Только просмотр · тайл 0…1 UV · U — красный, V — зелёный · 8 клеток на тайл. В meter_tile без ручного масштаба тайл = 1 м; legacy — прежняя развёртка.",true)
	_uv_legend.name = "ModelingUVLegend"
	_uv_legend.visible = false
	Ui.label(view_box, "Колесо — масштаб · MMB — орбита · Shift + MMB — панорама", true)
	_properties = Ui.panel(right, "sunken")
	_properties.size_flags_horizontal = Control.SIZE_FILL
	_properties.custom_minimum_size.x = T.px(320)
	var properties_box := Ui.column(_properties)
	Ui.label(properties_box, "Свойства", true)
	var scroll := ScrollContainer.new()
	scroll.name = "InspectorScroll"
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	properties_box.add_child(scroll)
	workspace.inspector = load(workspace._directory.path_join("inspector.gd")).new()
	workspace.inspector.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(workspace.inspector)
	workspace.inspector.operations_requested.connect(workspace.edit)
	workspace.inspector.topology_requested.connect(workspace._topology_requested)
	workspace.inspector.display({}, {})
	workspace.viewport.component_selected.connect(workspace._viewport_component_selection)
	# Only the viewport expands by default; both dividers remain draggable.

func _toggle(which: String) -> void:
	_priority = which
	if which == "parts": _parts_wanted = _parts_toggle.button_pressed
	else: _properties_wanted = _properties_toggle.button_pressed
	if workspace.size.x < T.px(590):
		var pressed := _parts_wanted if which == "parts" else _properties_wanted
		_compact_panel = which if pressed else ""
	_fit()

func _fit() -> void:
	if not is_instance_valid(_parts) or not is_instance_valid(_properties): return
	var parts := _parts_wanted
	var properties := _properties_wanted
	if workspace.size.x < T.px(980) and parts and properties:
		parts = _priority == "parts"
		properties = not parts
	if workspace.size.x < T.px(590):
		parts = _compact_panel == "parts" and _parts_wanted
		properties = _compact_panel == "properties" and _properties_wanted
	_view_box.visible = not (workspace.size.x < T.px(590) and (parts or properties))
	_parts.visible = parts
	_properties.visible = properties
	_parts_toggle.set_pressed_no_signal(parts)
	_properties_toggle.set_pressed_no_signal(properties)
	_parts_toggle.tooltip_text = "Дерево деталей. На узком экране показывается одна боковая панель."
	_properties_toggle.tooltip_text = "Свойства выделения. На узком экране показывается одна боковая панель."

func _connection_dialog() -> void:
	_connection = AcceptDialog.new()
	_connection.title = "Подключение и черновики"
	_connection.ok_button_text = "Готово"
	var form := VBoxContainer.new()
	Ui.label(form, "Локальный сервер", true)
	Ui.label(form, "Адрес: 127.0.0.1. Порт не изменяет подключение чата. Черновики хранятся вне игровых файлов.")
	var port_line := HBoxContainer.new()
	form.add_child(port_line)
	Ui.label(port_line, "Порт")
	var port := Ui.number(port_line, workspace.client.local_port, 1, 65535, 1)
	workspace.port_selector = port
	port.value_changed.connect(func(value):
		if workspace._working or workspace.client.busy:
			port.set_value_no_signal(workspace.client.local_port); return
		if int(value) == workspace.client.local_port: return
		workspace.client.local_port = int(value)
		workspace.client.identity.clear(); workspace._selection.clear(); workspace._elements.clear()
		workspace._build_tree(); workspace.viewport.clear(); workspace.inspector.display({}, {})
		workspace.status.text = "Выбран локальный порт %d. Прежний черновик доступен на прежнем сервере; подключитесь явно." % int(value))
	Ui.button(form, "Обновить / подключиться", workspace._connect_server, "accent")
	Ui.label(form, "Сохранённые черновики", true)
	workspace.sessions = Ui.choice(form, [])
	workspace.sessions.custom_minimum_size.x = T.px(240)
	Ui.button(form, "Восстановить выбранный", workspace._recover)
	Ui.style_dialog(_connection, form)
	workspace.add_child(_connection)

func _show_connection() -> void:
	Ui.popup(_connection, Vector2i(440, 300))
