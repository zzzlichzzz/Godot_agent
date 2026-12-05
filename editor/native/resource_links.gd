@tool
extends RefCounted
## Explicit resource exchange; no file IO or implicit authority transfer between modes.
const Ui = preload("modeling/ui.gd")
var host: Control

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

func bind_texture(path: String, source) -> void:
	var inspector = host.modeling.inspector
	if inspector._row.is_empty() or inspector._row.type == "group" or inspector._row.locked:
		host.graphics.status.text = "Сначала выберите незаблокированную деталь в моделировании."
		return
	var captured: Dictionary = host.modeling.client.identity.duplicate(true)
	var revision: int = host.modeling.client.revision
	var element: Dictionary = inspector._row.duplicate(true)
	var material: Dictionary = inspector._materials[element.material].duplicate(true)
	var body := VBoxContainer.new()
	Ui.label(body,"Текстура: "+path)
	Ui.label(body,"Деталь: "+str(element.name)+". Назначение изменит рабочую модель; файлы модели сохраняются отдельно.")
	Ui.label(body,"Вся текстура покрывает 1×1 м; разрешение PNG задаёт число текселей на метр.")
	var scope := Ui.choice(body,["Отдельный материал для этой детали","Общий материал: все использующие его детали"])
	Ui.label(body,"Повтор включён — он нужен для метровой плитки.")
	var dialog := ConfirmationDialog.new(); dialog.title = "Назначить текстуру модели"; dialog.get_ok_button().text = "Назначить"
	Ui.style_dialog(dialog,body); host.add_child(dialog)
	dialog.confirmed.connect(func():
		if host.modeling.client.identity != captured or host.modeling.client.revision != revision:
			host.graphics.status.text = "Модель изменилась: откройте назначение заново."; dialog.queue_free(); return
		var operations: Array = []
		var id: String = element.material
		if scope.selected == 0:
			id = "mat_"+Crypto.new().generate_random_bytes(8).hex_encode()
			material.id = id; material.name = str(element.name)+" · текстура"
			material.erase("texture")
			operations.append({"op":"material_add","material":material})
			operations.append({"op":"set","id":element.id,"changes":{"material":id}})
		operations.append({"op":"material_texture","id":id,"texture":{"path":path,"source":source,"filter":"nearest","repeat":true}})
		dialog.queue_free(); host.current_tab = 0; host.modeling.edit(operations))
	dialog.canceled.connect(dialog.queue_free); Ui.popup(dialog,Vector2i(620,420))
