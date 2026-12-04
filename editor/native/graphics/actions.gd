@tool
extends RefCounted
const Ui = preload("../modeling/ui.gd")
const T = preload("../agent_theme.gd")
var screen: Control

func dialog(title: String, body: Control, confirmed: Callable) -> ConfirmationDialog:
	var window := ConfirmationDialog.new(); window.title = title
	Ui.style_dialog(window,body)
	window.confirmed.connect(func(): confirmed.call(); window.queue_free())
	window.canceled.connect(window.queue_free)
	screen.add_child(window); Ui.popup(window,Vector2i(560,480))
	return window

func new_dialog() -> void:
	if screen._working: return
	var box := VBoxContainer.new()
	Ui.label(box,"Самостоятельный спрайт, тайл, фон или текстура. RGBA8 · 1–256 px · прозрачный фон.")
	var title := LineEdit.new(); title.text = "Новый рисунок"; T.style_input(title); box.add_child(title)
	Ui.label(box,"Ширина / высота, px")
	var width := Ui.number(box,32,1,256,1); var height := Ui.number(box,32,1,256,1)
	dialog("Новый пиксельный рисунок",box,func():
		screen._working = true
		var answer: Dictionary = await screen.client.command("new",{"name":title.text,"width":int(width.value),"height":int(height.value),"request_id":screen.client.request_id(),"chat_id":"manual"})
		screen._working = false
		if screen._answer(answer): await screen.refresh())

func import_dialog() -> void:
	screen.publication._path_dialog("Импорт PNG без записи в игру","res://art/image.png",func(path): screen.load_path(path))

func connection_dialog() -> void:
	var box := VBoxContainer.new()
	Ui.label(box,"Тот же локальный сервер, что у ИИ Агента. Смена порта отключает текущую сессию, но не удаляет восстановление.")
	screen.port_selector = Ui.number(box,screen.client.local_port,1024,65535,1)
	Ui.button(box,"Подключить выбранный порт",func():
		if screen._working or screen.client.busy: return
		screen.client.local_port = int(screen.port_selector.value)
		screen.client.identity = {}; screen._state = {}; screen._document = {}
		screen.canvas.blocked = true; screen.canvas._texture = null; screen.canvas.queue_redraw()
		screen.layers.clear(); screen.status.text = "Подключение изменено. Создайте рисунок или восстановите черновик.")
	screen.sessions = Ui.choice(box,[])
	Ui.button(box,"Найти черновики",screen.recover)
	Ui.button(box,"Восстановить выбранный",screen.reopen_selected)
	dialog("Графика · подключение и восстановление",box,func(): pass)

func resize_dialog() -> void:
	if screen._document.is_empty(): return
	var box := VBoxContainer.new()
	Ui.label(box,"Размер без сглаживания и масштабирования рисунка. Новая область прозрачная.")
	var width := Ui.number(box,screen._document["width"],1,256,1)
	var height := Ui.number(box,screen._document["height"],1,256,1)
	dialog("Размер холста · привязка слева сверху",box,func(): screen.edit([{"op":"resize","width":int(width.value),"height":int(height.value),"anchor":"top_left"}]))

func layer_action(kind: String) -> void:
	if screen._document.is_empty(): return
	var operation := {"op":kind}
	if kind != "layer_add": operation["layer"] = screen._layer
	if kind in ["layer_add","layer_duplicate"]:
		operation["id"] = "layer_"+screen.client.request_id()
		operation["name"] = "Новый слой" if kind == "layer_add" else str(screen.selected_layer()["name"])+" · копия"
	await screen.edit([operation])

func move_layer(delta: int) -> void:
	if screen._document.is_empty(): return
	for index in screen._document["layers"].size():
		if screen._document["layers"][index]["id"] == screen._layer:
			await screen.edit([{"op":"layer_move","layer":screen._layer,"index":clampi(index+delta,0,screen._document["layers"].size()-1)}]); return

func add_color() -> void:
	if screen._document.is_empty(): return
	var colors: Array = screen._document["palette"].duplicate(true)
	colors.append(screen.canvas.rgba())
	await screen.edit([{"op":"palette_set","colors":colors}])

func palette_dialog() -> void:
	if screen._document.is_empty() or screen._working: return
	var colors: Array = screen._document["palette"].duplicate(true)
	var captured_id: Dictionary = screen.client.identity.duplicate(true)
	var captured_revision: int = screen.client.revision
	var box := VBoxContainer.new()
	Ui.label(box,"Выберите цвет: заменить текущим RGBA кисти либо удалить. Пиксели рисунка не перекрашиваются.")
	var choice := Ui.choice(box,[])
	var rebuild := func():
		choice.clear()
		for value in colors: choice.add_item("#"+Color8(int(value[0]),int(value[1]),int(value[2]),int(value[3])).to_html())
	rebuild.call()
	Ui.button(box,"Заменить выбранный текущим цветом",func():
		if choice.selected >= 0: colors[choice.selected] = screen.canvas.rgba(); rebuild.call())
	Ui.button(box,"Удалить выбранный",func():
		if colors.size() > 1 and choice.selected >= 0: colors.remove_at(choice.selected); rebuild.call())
	dialog("Редактировать палитру",box,func():
		if screen.client.identity != captured_id or screen.client.revision != captured_revision:
			screen.status.text = "Рисунок изменился: откройте палитру заново."
		else: await screen.edit([{"op":"palette_set","colors":colors}]))

func rasterize_dialog() -> void:
	if screen.selected_layer().get("kind","") != "shader": screen.status.text = "Выберите шейдерный слой."; return
	var box := VBoxContainer.new()
	Ui.label(box,"Превратить принятые пиксели в рисуемый слой? Связь с генератором у этого слоя исчезнет. Undo вернёт её.")
	dialog("Растрировать слой",box,func(): screen.edit([{"op":"rasterize","layer":screen._layer}]))

func close_dialog() -> void:
	if screen.client.identity.is_empty() or screen._working: return
	var box := VBoxContainer.new()
	Ui.label(box,"Закрыть текущий рисунок? Несохранённые изменения будут явно отброшены; опубликованные файлы не удаляются.")
	dialog("Закрыть рисунок без сохранения",box,func():
		var answer: Dictionary = await screen.client.command("close",{"discard":true})
		if screen._answer(answer):
			screen.client.identity = {}; screen._document = {}; screen._state = {}
			screen.canvas.document = {}; screen.canvas._texture = null; screen.canvas.queue_redraw()
			screen.layers.clear(); screen.status.text = "Рисунок закрыт.")

func generator_dialog(edit_existing: bool = false) -> void:
	if screen._document.is_empty() or screen._working: return
	var selected: Dictionary = screen.selected_layer().duplicate(true)
	if edit_existing and selected.get("kind","") != "shader": screen.status.text = "Выберите шейдерный слой."; return
	var answer: Dictionary = await screen.client.command("generators")
	if not screen._answer(answer): return
	screen.generator.descriptors = answer["result"]["items"]
	var box := VBoxContainer.new()
	Ui.label(box,"GPU-генератор создаёт новый слой; текущий рисунок не меняется до принятия. Произвольный код не исполняется.")
	var presets: Array = screen.generator.descriptors["presets"]
	var choice := Ui.choice(box,["Шахматная сетка","Градиент","Пиксельный шум","Дерево"])
	var color_a := ColorPickerButton.new(); color_a.color = screen.color.color; box.add_child(color_a)
	var color_b := ColorPickerButton.new(); color_b.color = Color(0.12,0.16,0.22,1); box.add_child(color_b)
	Ui.label(box,"Масштаб узора / seed",true)
	var scale := Ui.number(box,4,1,64,1); var seed := Ui.number(box,0,0,65535,1)
	if edit_existing:
		var saved: Dictionary = selected["generator"]
		for index in presets.size():
			if presets[index]["id"] == saved["preset"]: choice.select(index)
		var first: Array = saved["params"]["color_a"]; var second: Array = saved["params"]["color_b"]
		color_a.color = Color8(int(first[0]),int(first[1]),int(first[2]),int(first[3]))
		color_b.color = Color8(int(second[0]),int(second[1]),int(second[2]),int(second[3]))
		scale.value = saved["params"]["scale"]; seed.value = saved["params"]["seed"]
	var preview := TextureRect.new(); preview.custom_minimum_size = Vector2(0,T.px(160)); preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	preview.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED; preview.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST; box.add_child(preview)
	var pending := {"pixels":"","recipe":{},"key":""}
	var recipe_now := func(): return {"version":1,"preset":presets[choice.selected]["id"],"params":{"color_a":[color_a.color.r8,color_a.color.g8,color_a.color.b8,color_a.color.a8],"color_b":[color_b.color.r8,color_b.color.g8,color_b.color.b8,color_b.color.a8],"scale":int(scale.value),"seed":int(seed.value)}}
	var window := ConfirmationDialog.new(); window.title = "Шейдер → пиксельный слой"; window.ok_button_text = "Принять в новый слой"
	if edit_existing: window.title = "Настроить шейдерный слой"; window.ok_button_text = "Обновить выбранный слой"
	window.get_ok_button().disabled = true
	var captured_id: Dictionary = screen.client.identity.duplicate(true)
	var captured_revision: int = screen.client.revision
	var invalidate := func(_unused = null): window.get_ok_button().disabled = true
	choice.item_selected.connect(invalidate); color_a.color_changed.connect(invalidate); color_b.color_changed.connect(invalidate)
	scale.value_changed.connect(invalidate); seed.value_changed.connect(invalidate)
	Ui.button(box,"Сгенерировать предпросмотр",func():
		window.get_ok_button().disabled = true
		var recipe: Dictionary = recipe_now.call()
		var result: Dictionary = await screen.generator.bake(int(screen._document["width"]),int(screen._document["height"]),recipe)
		if not is_instance_valid(window): return
		if result.get("ok",false):
			pending["pixels"] = result["pixels"]; pending["recipe"] = recipe
			preview.texture = ImageTexture.create_from_image(result["image"])
			window.get_ok_button().disabled = recipe != recipe_now.call()
		else: screen.status.text = result["message"])
	Ui.style_dialog(window,box)
	window.confirmed.connect(func():
		if screen.client.identity != captured_id or screen.client.revision != captured_revision:
			screen.status.text = "Рисунок изменён после предпросмотра генератора. Создайте новый предпросмотр."
		elif not pending["pixels"].is_empty() and pending["recipe"] == recipe_now.call():
			var operation := {"op":"shader_set","layer":selected.get("id",""),"generator":pending["recipe"],"pixels":pending["pixels"]}
			if not edit_existing:
				operation.erase("layer"); operation["op"] = "shader_add"
				operation["id"] = "layer_"+screen.client.request_id(); operation["name"] = "Шейдер · "+pending["recipe"]["preset"]
			await screen.edit([operation])
		window.queue_free())
	window.canceled.connect(window.queue_free)
	screen.add_child(window); Ui.popup(window,Vector2i(600,660))
