extends SceneTree
## Genuine provider; no fake packets, alternate executor, or image transmission.
func _initialize():
	call_deferred("check_provider")

func check_provider():
	create_timer(160).timeout.connect(func(): quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	var window = Window.new()
	window.title = "Modeling real provider context consent and automatic completion"
	window.size = Vector2i(1440,900)
	root.add_child(window)
	var screen = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	screen.chat_source = func(): return fixture.chat_id
	window.add_child(screen)
	screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	await process_frame
	screen.port_selector.value=int(fixture.port)
	await screen._new()
	assert(screen.client.identity.get("chat_id")==fixture.chat_id,screen.status.text)
	var ai=screen.ai
	var task="Создай игровой сундук. Общий bbox XYZ строго 1.2 x 0.8 x 0.8 метра, minY=0, допуск 0.001 м. Четыре симметричные ножки, отдельная крышка, два отдельных обруча (внутри общего bbox). Используй стабильные ID body, lid, legFL, legFR, legBL, legBR, bandL, bandR. Повернуть крышку можно независимо через pivot на задней кромке. Задай древесный и металлический материалы. Загрузи нужные разделы modeling_skill, создай draft, примени атомарный batch, проверь диагностику и предложи результат командой draft_offer. Не запрашивай и не пиши файлы. Изображения не передаются."
	await ai._prepare(task)
	assert(not ai._scope.is_empty(),screen.status.text)
	var consent
	for child in ai.get_children():
		if child is ConfirmationDialog: consent=child
	assert(consent!=null)
	assert(consent.title.contains("согласие"))
	consent.confirmed.emit()
	consent.hide()
	await process_frame
	while ai.client.busy or not ai.turn_id.is_empty(): await process_frame
	if screen.client.revision!=1:
		push_error("Real provider did not complete automatic application: "+screen.status.text)
		window.queue_free(); await process_frame; quit(41); return
	assert(not is_instance_valid(ai._preview_node),"Completion must not ask for separate model-edit acceptance")
	var state=await screen.client.command("state")
	assert(state.get("ok",false),str(state))
	var summary=state.result.summary
	var size=summary.bounds.size
	assert(absf(size[0]-1.2)<=.001 and absf(size[1]-.8)<=.001 and absf(size[2]-.8)<=.001,str(summary))
	assert(absf(summary.bounds.min[1])<=.001,str(summary))
	assert(screen._elements.size()>=8,screen.status.text)
	for frame in range(4):
		await process_frame
		await RenderingServer.frame_post_draw
	assert(window.get_texture().get_image().save_png(fixture.screenshot)==OK)
	for id in ["body","lid","legFL","legFR","legBL","legBR","bandL","bandR"]:
		assert(screen._elements.has(id),"Missing required independent part: "+id)
	var parts=screen._elements.size()
	await screen._history("undo")
	assert(screen._elements.is_empty(),"Automatically applied AI result must be exactly one undo")
	var evidence=FileAccess.open(fixture.evidence,FileAccess.WRITE)
	evidence.store_string(JSON.stringify({"accepted":true,"automatic_apply":true,"undo_empty":true,"parts":parts,
		"size":size,"min_y":summary.bounds.min[1],"images_sent":false}))
	evidence.close()
	window.queue_free()
	await process_frame
	print("MODELING_NATIVE_REAL_PROVIDER_OK")
	quit(0)
