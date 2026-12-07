@tool
extends RefCounted
## Explicit resource exchange; no file IO or implicit authority transfer between modes.
signal texture_bound(answer: Dictionary)
const Ui = preload("modeling/ui.gd")
var host: Control
var _binding := false

class TextureDecision extends RefCounted:
	signal decided(selected: int)
	var complete := false
	func settle(selected: int) -> void:
		if complete: return
		complete = true
		decided.emit(selected)

func attach(workbench: Control) -> void:
	host = workbench
	host.modeling.inspector.texture_open_requested.connect(func(path): host.open_graphics(path))
	host.modeling.inspector.texture_assign_requested.connect(func():
		host.modeling.publication._path_dialog("PNG для материала · исходник можно открыть отдельно","res://art/texture.png",func(path): bind_texture(path,null)))
	host.graphics.texture_requested.connect(func():
		var path: String = host.graphics._state.get("source_path","")
		if path.is_empty() or host.graphics._state.get("dirty",true):
			host.graphics.status.text = "Сначала сохраните рисунок: материал использует опубликованный PNG, не несохранённый черновик."
			return
		bind_texture(path.trim_suffix(".gagraphics.json")+".png",path))
	host.graphics.publication.files_changed.connect(func(_paths):
		if not host.modeling.client.identity.is_empty(): host.modeling.refresh())

func _binding_result(answer: Dictionary) -> Dictionary:
	if answer.get("ok",false):
		host.graphics.status.text = "PNG назначен модели; обновление и выделение готовы. Файлы модели сохраняются отдельно."
	else:
		var text: String = str(answer.get("message","Назначение PNG не завершено."))
		if answer.get("applied",false): text = "Назначение применено, но вид/выделение не готовы. Не повторяйте назначение; Модель → Подключение и черновики… → Обновить / подключиться. " + text
		host.modeling.status.text = text; host.graphics.status.text = text
	texture_bound.emit(answer)
	return answer

func bind_texture(path: String, source) -> Dictionary:
	if _binding or host.modeling._working:
		return _binding_result({"ok":false,"kind":"unavailable","phase":"assignment","applied":false,"message":"Дождитесь завершения текущей операции назначения/обновления."})
	var inspector = host.modeling.inspector
	if inspector._row.is_empty() or inspector._row.type == "group" or inspector._row.locked:
		return _binding_result({"ok":false,"kind":"denied","phase":"assignment","applied":false,"message":"Сначала выберите незаблокированную деталь в моделировании."})
	_binding = true
	var captured: Dictionary = host.modeling.client.identity.duplicate(true)
	var revision: int = host.modeling.client.revision
	var element: Dictionary = inspector._row.duplicate(true)
	var material_id: String = inspector.texture_material_id()
	var material: Dictionary = inspector._materials.get(material_id,{}).duplicate(true)
	if material_id.is_empty() or material.is_empty():
		_binding = false
		return _binding_result({"ok":false,"kind":"denied","phase":"assignment","applied":false,"message":"У indexed mesh не найден материал граней. Обновите модель и повторите."})
	var body := VBoxContainer.new()
	Ui.label(body,"Текстура: "+path)
	Ui.label(body,"Деталь: "+str(element.name)+". Назначение изменит рабочую модель; файлы модели сохраняются отдельно.")
	var indexed_mesh: bool = element.type == "mesh"
	Ui.label(body,"Материал: %s · ID: %s" % [material.get("name",material_id),material_id])
	Ui.label(body,"Сохраняются UV-углы mesh: без автоматической развёртки и пересчёта в метры." if indexed_mesh else "Вся текстура покрывает 1×1 м; разрешение PNG задаёт число текселей на метр.")
	var scope := Ui.choice(body,["Общий материал: все использующие его грани и детали"] if indexed_mesh else ["Отдельный материал для этой детали","Общий материал: все использующие его детали"])
	Ui.label(body,"Повтор PNG включён.")
	var dialog := ConfirmationDialog.new(); dialog.title = "Назначить текстуру модели"; dialog.get_ok_button().text = "Назначить"
	Ui.style_dialog(dialog,body); host.add_child(dialog)
	var decision := TextureDecision.new()
	dialog.confirmed.connect(func(): decision.settle(scope.selected))
	dialog.canceled.connect(func(): decision.settle(-1))
	dialog.tree_exiting.connect(func(): decision.settle(-1))
	Ui.popup(dialog,Vector2i(620,420))
	var selected: int = await decision.decided
	# Completion can immediately start another action inside the button callback.
	# Release the exclusive window before emitting/returning, not on a later frame.
	dialog.hide()
	dialog.queue_free()
	if selected < 0:
		_binding = false
		return _binding_result({"ok":false,"kind":"denied","phase":"cancelled","applied":false,"message":"Назначение PNG отменено. Модель не изменена."})
	if host.modeling.client.identity != captured or host.modeling.client.revision != revision:
		_binding = false
		return _binding_result({"ok":false,"kind":"stale_plan","phase":"assignment","applied":false,"message":"Модель изменилась: откройте назначение PNG заново."})
	var operations: Array = []
	var id: String = material_id
	if selected == 0 and not indexed_mesh:
		id = "mat_"+Crypto.new().generate_random_bytes(8).hex_encode()
		material.id = id; material.name = str(element.name)+" · текстура"
		material.erase("texture")
		operations.append({"op":"material_add","material":material})
		operations.append({"op":"set","id":element.id,"changes":{"material":id}})
	operations.append({"op":"material_texture","id":id,"texture":{"path":path,"source":source,"filter":"nearest","repeat":true}})
	host.current_tab = 0
	var answer: Dictionary = await host.modeling.edit(operations)
	_binding = false
	return _binding_result(answer)
