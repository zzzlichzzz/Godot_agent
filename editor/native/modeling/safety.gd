@tool
extends Node
## Presentation only: qualification, repair planning and authority remain on the server.
signal completed(answer: Dictionary)
var workspace: Control
var gate_enabled := false
var generation := 0
var request_data := {"profile":"godot463_compatibility_v1","motions":[]}
var _report: Dictionary = {}
var _reported_context: Dictionary = {}
var _prepared: Dictionary = {}
var _prepared_context: Dictionary = {}
var _preview: Node
var _dialog: AcceptDialog
var _summary: Label
var _details: TextEdit
var _motion: CheckBox
var _group: OptionButton
var _axis: OptionButton
var _minimum: SpinBox
var _maximum: SpinBox
var _findings: OptionButton
var _selected: OptionButton
var _reference: OptionButton
var _gate: CheckButton
var _evaluate: Button
var _repair: Button
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")

func publication_context() -> Dictionary:
	return {"enabled":gate_enabled,"generation":generation,"request":request_data.duplicate(true)}

func set_gate(enabled: bool) -> void:
	if gate_enabled!=enabled: gate_enabled=enabled; generation+=1
	if is_instance_valid(_gate): _gate.set_pressed_no_signal(enabled)
	workspace.status.text = "Экспорт с требованием подтверждённого рендера включён: сейчас renderer evidence отсутствует, такая публикация будет отклонена." if enabled else "Требование безопасности рендера выключено. Обычный экспорт не является гарантией отсутствия z-fighting."

func _context() -> Dictionary:
	return {"identity":workspace.client.identity.duplicate(true),"revision":workspace.client.revision,
		"port":workspace.client.local_port,"request":request_data.duplicate(true)}

func _refusal(kind: String, message: String, phase: String = "safety") -> Dictionary:
	return {"ok":false,"kind":kind,"message":message,"phase":phase}

func _done(answer: Dictionary, applied: bool = false) -> Dictionary:
	var result: Dictionary = workspace._complete(answer,applied)
	completed.emit(result)
	return result

func _available() -> bool:
	return not workspace._working and not workspace.client.busy and not workspace.client.identity.is_empty()

func open() -> void:
	if not _available():
		_done(_refusal("unavailable","Сначала откройте модель и дождитесь завершения текущей операции.")); return
	if is_instance_valid(_dialog): _dialog.queue_free()
	_dialog = AcceptDialog.new(); _dialog.title = "Геометрия: условная численная квалификация"
	_dialog.wrap_controls=false
	_dialog.ok_button_text = "Закрыть — не менять модель"
	add_child(_dialog)
	var body := VBoxContainer.new(); body.name="SafetyDialogBody"
	var notice := Ui.label(body,"qualified — условная математика. Рендер Godot НЕ подтверждён; гарантии отсутствия z-fighting нет.")
	notice.name="SafetyQualificationNotice"
	_summary = Ui.label(body,"Отчёт ещё не получен.")
	_summary.max_lines_visible=2
	var actions := HBoxContainer.new(); body.add_child(actions)
	_evaluate = Ui.button(actions,"Обновить локальный отчёт",query,"accent")
	_repair = Ui.button(actions,"Ремонт: подготовить preview",_prepare_from_form)
	var scroll := ScrollContainer.new()
	scroll.name="SafetyFormScroll"
	scroll.custom_minimum_size=Vector2(0,T.px(64)); scroll.size_flags_vertical=Control.SIZE_EXPAND_FILL
	scroll.vertical_scroll_mode=ScrollContainer.SCROLL_MODE_AUTO
	scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED; body.add_child(scroll)
	var box := VBoxContainer.new()
	box.size_flags_horizontal=Control.SIZE_EXPAND_FILL; scroll.add_child(box)
	Ui.label(box,"Профиль: Godot 4.6.3 Compatibility · перспектива near ≥ 0,05 м · камера ≤ 20 м от центра · радиус ≤ 2 м · координаты ±100 м · непрозрачные односторонние поверхности. Дополнительные численные/растровые предпосылки ещё не подтверждены.",true)
	_motion = CheckBox.new(); _motion.text = "Явно проверить полный диапазон одного шарнира"; box.add_child(_motion)
	var line := HBoxContainer.new(); box.add_child(line)
	_group = Ui.choice(line,[])
	for id in workspace._elements:
		var row: Dictionary = workspace._elements[id]
		if row.type=="group": _group.add_item(str(row.name)+" · "+id); _group.set_item_metadata(_group.item_count-1,id)
	_axis = Ui.choice(line,["X","Y","Z"])
	_minimum = Ui.number(line,0,-360,360,.1); _minimum.tooltip_text = "Минимальный угол, градусы"
	_maximum = Ui.number(line,98,-360,360,.1); _maximum.tooltip_text = "Максимальный угол, градусы"
	var motions: Array = request_data.motions
	if motions.size()==1:
		_motion.button_pressed=true
		for index in _group.item_count:
			if _group.get_item_metadata(index)==motions[0].group: _group.select(index)
		_axis.select(["x","y","z"].find(motions[0].axis))
		_minimum.value=motions[0].min_deg; _maximum.value=motions[0].max_deg
	Ui.label(box,"Без диапазона проверяется только статическая поза. Снимки нескольких углов не доказывают безопасность движения; неподдержанный или незавершённый анализ остаётся unverified.",true)
	_details = TextEdit.new(); _details.editable=false; _details.custom_minimum_size=Vector2(0,T.px(160))
	_details.size_flags_vertical=Control.SIZE_EXPAND_FILL; T.style_input(_details); box.add_child(_details)
	_findings = Ui.choice(box,[])
	Ui.label(box,"Необязательный ремонт: явно выберите меньший декор и опорную деталь. Предложение перемещает только декор по нормали; сначала отдельный preview, затем один Undo. Это не гарантированный ремонт.",true)
	var parts := HBoxContainer.new(); body.add_child(parts)
	_selected = Ui.choice(parts,["— перемещаемый декор —"]); _reference = Ui.choice(parts,["— опорная деталь —"])
	for id in workspace._elements:
		var row: Dictionary = workspace._elements[id]
		if row.type=="group": continue
		for options in [_selected,_reference]:
			options.add_item(str(row.name)+" · "+id); options.set_item_metadata(options.item_count-1,id)
		if workspace._selection==[id]: _selected.select(_selected.item_count-1)
	_gate = CheckButton.new(); _gate.text = "При экспорте требовать подтверждённую безопасность рендера"
	_gate.set_pressed_no_signal(gate_enabled); _gate.toggled.connect(set_gate); body.add_child(_gate)
	var gate_notice := Ui.label(body,"По умолчанию выключено. Сейчас с опцией экспорт блокируется: рендер не подтверждён. Без опции гарантия не заявляется.",true)
	gate_notice.name="SafetyGateNotice"
	for control in [_motion,_group,_axis,_minimum,_maximum]:
		if control is OptionButton: control.item_selected.connect(_change_request)
		elif control is BaseButton: control.toggled.connect(_change_request)
		else: control.value_changed.connect(_change_request)
	T.style_dialog(_dialog,body)
	_render_report(); _update_ready()
	Ui.popup(_dialog,Vector2i(880,760))
	_fit_dialog_content()

func _fit_dialog_content() -> void:
	# Wrapped labels initially have an enormous minimum at zero width. Godot's
	# AcceptDialog keeps that old child rectangle after the labels reflow, even
	# with a bounded window. Refit only our styled surface above the real button.
	var surface := _dialog.get_node_or_null("AgentDialogSurface") as Control
	if surface==null: return
	var bottom := _dialog.get_ok_button().get_global_rect().position.y-T.px(8)
	var available := Vector2(_dialog.size.x-2*surface.position.x,bottom-surface.position.y).max(Vector2.ZERO)
	if surface.size!=available: surface.size=available

func _change_request(_value) -> void:
	var request := _form_request()
	if request!=request_data: request_data=request; generation+=1
	_update_ready()

func _form_request() -> Dictionary:
	var motions: Array = []
	if is_instance_valid(_motion) and _motion.button_pressed:
		motions.append({"group":str(_group.get_item_metadata(_group.selected)) if _group.selected>=0 else "",
			"axis":["x","y","z"][_axis.selected],"min_deg":_minimum.value,"max_deg":_maximum.value})
	return {"profile":"godot463_compatibility_v1","motions":motions}

func _process(_delta: float) -> void:
	if is_instance_valid(_dialog) and _dialog.visible:
		_fit_dialog_content()
		_update_ready()

func _update_ready() -> void:
	if not is_instance_valid(_repair): return
	var stale := _reported_context!=_context() or _form_request()!=request_data
	_repair.disabled = not _available() or stale or _report.get("findings",[]).is_empty()
	_evaluate.disabled = not _available()
	if not _report.is_empty():
		_summary.text = ("УСТАРЕЛ — обновите отчёт. " if stale else "")+_summary_text()
		_summary.tooltip_text=_summary.text

func _summary_text() -> String:
	return "r%d · исходник валиден: %s · условно: %s · рендер не подтверждён · зазор %.6f м" % [int(_reported_context.get("revision",-1)),str(_report.get("document_valid")),str(_report.get("qualification","unverified")),float(_report.get("clearance_m",0))]

func _render_report() -> void:
	if not is_instance_valid(_details): return
	_details.text = JSON.stringify(_report,"  ")
	_findings.clear()
	for index in _report.get("findings",[]).size():
		var row: Dictionary = _report.findings[index]
		_findings.add_item("%d · %s · %s · треугольники %s" % [index,str(row.get("code","unverified")),str(row.get("pair",[])),str(row.get("triangles",[]))])
	if _report.is_empty(): _summary.text="Отчёт ещё не получен."
	else: _summary.text=_summary_text()

func _adopt(answer: Dictionary, context: Dictionary) -> Dictionary:
	if not answer.get("ok",false): return answer
	var result: Dictionary = answer.get("result",{})
	if context!=_context() or int(result.get("revision",-1))!=context.revision:
		return _refusal("stale_plan","Модель или запрос изменились во время проверки. Получите свежий отчёт.")
	_report=result.get("report",{}).duplicate(true); _reported_context=context.duplicate(true)
	_render_report()
	return answer

func query() -> Dictionary:
	if not _available(): return _done(_refusal("unavailable","Дождитесь текущей операции и откройте модель."))
	var request := _form_request()
	if request!=request_data: request_data=request; generation+=1
	var context := _context()
	workspace._working=true
	var answer: Dictionary = await workspace.client.command("safety_report",{"expected_revision":context.revision,"safety_request":request_data.duplicate(true)})
	answer=_adopt(answer,context)
	workspace._working=false
	if answer.get("ok",false): workspace.status.text=_summary_text()+". Файлы и модель не изменены; данные не отправлены AI/MCP."
	_update_ready()
	return _done(answer)

func _prepare_from_form() -> void:
	await prepare_repair(str(_selected.get_item_metadata(_selected.selected)),str(_reference.get_item_metadata(_reference.selected)),_findings.selected)

func prepare_repair(selected: String, reference: String, finding_index: int) -> Dictionary:
	if not _available(): return _done(_refusal("unavailable","Дождитесь завершения текущей операции.","repair"))
	if _report.is_empty() or _reported_context!=_context() or _form_request()!=request_data:
		return _done(_refusal("stale_plan","Сначала получите свежий отчёт для этой модели и полного диапазона.","repair"))
	if is_instance_valid(_preview):
		if is_instance_valid(_preview.dialog) and _preview.dialog.visible:
			return _done(_refusal("unavailable","Сначала примите или отклоните открытый preview ремонта.","repair"))
		_preview.queue_free(); _preview=null
	var context := _context()
	workspace._working=true
	var answer: Dictionary = await workspace.client.command("safety_repair_prepare",{"expected_revision":context.revision,
		"request_id":workspace.client.request_id(),"selected_id":selected,"reference_id":reference,
		"finding_index":finding_index,"safety_request":request_data.duplicate(true)})
	if answer.get("ok",false) and context==_context():
		_prepared=answer.result.duplicate(true); _prepared_context=context.duplicate(true)
		var state: Dictionary = await workspace.client.command("draft_state",{"draft_id":_prepared.draft_id})
		if state.get("ok",false):
			_preview=load(get_script().resource_path.get_base_dir().path_join("proposal.gd")).new()
			_preview.workspace=workspace; _preview.client=workspace.client; add_child(_preview)
			if is_instance_valid(_dialog): _dialog.hide()
			await _preview.show_draft(state.result,"safety_repair")
			if is_instance_valid(_preview.dialog): _preview.decided.connect(decide)
			else: answer=_refusal("unavailable","Черновик подготовлен, но preview не загрузился. Рабочая модель не изменена.","preview")
		else: answer=state
	elif answer.get("ok",false): answer=_refusal("stale_plan","Модель изменилась во время подготовки; ремонт не применён.","repair")
	workspace._working=false
	if answer.get("ok",false): workspace.status.text="Подготовлен только preview ремонта. Рабочая модель и файлы не изменены."
	return _done(answer)

func decide(approved: bool) -> Dictionary:
	if not _available(): return _done(_refusal("unavailable","Дождитесь завершения текущей операции.","repair"))
	if _prepared.is_empty() or _prepared_context.identity!=workspace.client.identity or _prepared_context.port!=workspace.client.local_port:
		return _done(_refusal("stale_plan","Документ или подключение изменились; подготовьте новый ремонт.","repair"))
	workspace._working=true
	var answer: Dictionary = await workspace.client.request({"action":"draft_accept" if approved else "draft_reject",
		"identity":_prepared_context.identity.duplicate(true),"expected_revision":_prepared_context.revision,
		"draft_id":_prepared.draft_id,"request_id":workspace.client.request_id()})
	var applied: bool = approved and answer.get("ok",false)
	if answer.get("ok",false):
		if is_instance_valid(_preview): _preview.queue_free(); _preview=null
		if applied:
			var refreshed: Dictionary = await workspace._refresh_locked()
			if refreshed.get("ok",false):
				var context := _context()
				var reported: Dictionary = await workspace.client.command("safety_report",{"expected_revision":context.revision,"safety_request":request_data.duplicate(true)})
				var adopted := _adopt(reported,context)
				if not adopted.get("ok",false): answer=adopted
			else: answer=refreshed
	elif approved and is_instance_valid(_preview) and is_instance_valid(_preview.dialog):
		_preview.dialog.get_ok_button().disabled=true
	workspace._working=false
	if answer.get("ok",false):
		workspace.status.text="Ремонт применён одним Undo; "+_summary_text()+". Файлы не записаны." if applied else "Ремонт отклонён. Рабочая модель, история и файлы не изменены."
		if is_instance_valid(_dialog): Ui.popup(_dialog,Vector2i(880,760))
	_update_ready()
	return _done(answer,applied)
