@tool
extends Control
## Input/viewport primitive. Authoritative raster algorithms live in graphics.editor.
signal operation_requested(operation: Dictionary)
signal color_picked(color: Color)
signal selection_changed(rect: Rect2i)
signal pointer_changed(pixel: Vector2i)
signal tool_changed(value: String)
signal history_requested(action: String)
var document: Dictionary = {}
var layer_id := ""
var tool := "paint"
var ink := Color(0.95,0.55,0.28,1)
var brush_size := 1
var filled := false
var grid := true
var tile_preview := false
var blocked := false
var zoom := 10.0
var pan := Vector2.ZERO
var selection := Rect2i()
var clipboard: Image
var _image: Image
var _texture: ImageTexture
var _points: Array = []
var _start := Vector2i(-1,-1)
var _end := Vector2i(-1,-1)
var _drawing := false
var _panning := false
var _hover := Vector2i(-1,-1)
var _gesture_layer := ""

func _ready() -> void:
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_STOP
	focus_mode = Control.FOCUS_ALL
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	custom_minimum_size = Vector2(160,160)
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	resized.connect(queue_redraw)
	visibility_changed.connect(func():
		if not is_visible_in_tree(): cancel_gesture())
	mouse_exited.connect(func(): _hover = Vector2i(-1,-1); queue_redraw())

func cancel_gesture() -> void:
	_drawing = false; _panning = false; _points.clear(); queue_redraw()

func display(doc: Dictionary, composite: String) -> void:
	var changed: bool = document.get("id","") != doc.get("id","") or document.get("width",0) != doc.get("width",0) or document.get("height",0) != doc.get("height",0)
	if changed or document.get("revision",-1) != doc.get("revision",-1): cancel_gesture()
	document = doc.duplicate(true)
	_image = Image.create_from_data(int(doc["width"]),int(doc["height"]),false,Image.FORMAT_RGBA8,Marshalls.base64_to_raw(composite))
	_texture = ImageTexture.create_from_image(_image)
	if changed:
		selection = Rect2i()
		fit()
	queue_redraw()

func fit() -> void:
	if document.is_empty(): return
	zoom = clampf(floor(minf((size.x-48)/float(document["width"]),(size.y-48)/float(document["height"]))),1,64)
	pan = Vector2.ZERO
	queue_redraw()

func origin() -> Vector2:
	return (size-Vector2(document.get("width",0),document.get("height",0))*zoom)*0.5+pan

func pixel_at(position: Vector2, bounded: bool = false) -> Vector2i:
	var p := Vector2i(((position-origin())/zoom).floor())
	if bounded and not document.is_empty():
		p.x = clampi(p.x,0,int(document["width"])-1)
		p.y = clampi(p.y,0,int(document["height"])-1)
	return p

func valid_pixel(pixel: Vector2i) -> bool:
	return not document.is_empty() and pixel.x >= 0 and pixel.y >= 0 and pixel.x < int(document["width"]) and pixel.y < int(document["height"])

func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO,size),Color(0.085,0.1,0.12))
	if _texture == null: return
	var top := origin()
	var pixels := Vector2(document["width"],document["height"])
	var area := Rect2(top,pixels*zoom)
	# Checker is presentation only, including transparent output pixels.
	for y in range(0,int(document["height"]),8):
		for x in range(0,int(document["width"]),8):
			draw_rect(Rect2(top+Vector2(x,y)*zoom,Vector2(mini(8,int(document["width"])-x),mini(8,int(document["height"])-y))*zoom),Color(0.22,0.24,0.27) if (x/8+y/8)%2 == 0 else Color(0.16,0.18,0.21))
	_draw_underlay(area)
	if tile_preview:
		for y in range(-1,2):
			for x in range(-1,2):
				draw_texture_rect(_texture,Rect2(top+Vector2(x,y)*area.size,area.size),false,Color(1,1,1,1 if x == 0 and y == 0 else 0.45))
	else: draw_texture_rect(_texture,area,false)
	if grid and zoom >= 6:
		for x in range(int(pixels.x)+1): draw_line(top+Vector2(x*zoom,0),top+Vector2(x*zoom,area.size.y),Color(0,0,0,0.22))
		for y in range(int(pixels.y)+1): draw_line(top+Vector2(0,y*zoom),top+Vector2(area.size.x,y*zoom),Color(0,0,0,0.22))
	draw_rect(area,Color(0.6,0.65,0.7),false)
	if selection.has_area(): draw_rect(Rect2(top+Vector2(selection.position)*zoom,Vector2(selection.size)*zoom),Color(1,0.75,0.3),false,2)
	if valid_pixel(_hover): draw_rect(Rect2(top+Vector2(_hover)*zoom,Vector2.ONE*zoom),Color.WHITE,false,1)
	if _drawing:
		if tool in ["rectangle","ellipse","select"]:
			var rect := gesture_rect()
			draw_rect(Rect2(top+Vector2(rect.position)*zoom,Vector2(rect.size)*zoom),ink if tool != "select" else Color.WHITE,false,2)
		elif tool == "line": draw_line(top+(Vector2(_start)+Vector2(0.5,0.5))*zoom,top+(Vector2(_end)+Vector2(0.5,0.5))*zoom,ink,1)
		else:
			for point in _points: draw_rect(Rect2(top+Vector2(point[0],point[1])*zoom,Vector2.ONE*zoom),Color(ink,0.7))

func gesture_rect() -> Rect2i:
	var first := Vector2i(mini(_start.x,_end.x),mini(_start.y,_end.y))
	return Rect2i(first,Vector2i(absi(_end.x-_start.x)+1,absi(_end.y-_start.y)+1))

func _draw_underlay(_area: Rect2) -> void:
	pass # Optional presentation-only extension (animation onion skin).

func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_MIDDLE:
			_panning = event.pressed; accept_event(); return
		if event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:
			var before: Vector2 = (event.position-origin())/zoom
			zoom = clampf(zoom*(1.25 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 0.8),0.5,64)
			pan += event.position-(origin()+before*zoom)
			queue_redraw(); accept_event(); return
		if event.button_index != MOUSE_BUTTON_LEFT: return
		if not event.pressed:
			if _drawing: _finish()
			return
		grab_focus()
		var at := pixel_at(event.position)
		if blocked or not valid_pixel(at) or layer_id.is_empty(): return
		if tool == "pick": color_picked.emit(_image.get_pixelv(at)); return
		if tool == "fill": operation_requested.emit({"op":"fill","layer":layer_id,"at":[at.x,at.y],"color":rgba()}); return
		_start = at; _end = at; _points = [[at.x,at.y]]; _gesture_layer = layer_id; _drawing = true
		queue_redraw(); accept_event()
	elif event is InputEventMouseMotion:
		if _panning: pan += event.relative; queue_redraw(); accept_event(); return
		var at := pixel_at(event.position,_drawing)
		_hover = at; queue_redraw()
		pointer_changed.emit(at)
		if _drawing:
			_end = at
			if _points.size() < 65536 and _points.back() != [at.x,at.y]: _points.append([at.x,at.y])
			queue_redraw()
	elif event is InputEventKey and event.pressed and not event.echo:
		if event.ctrl_pressed and event.keycode == KEY_Z:
			cancel_gesture(); history_requested.emit("redo" if event.shift_pressed else "undo"); accept_event(); return
		if not event.ctrl_pressed and not event.alt_pressed and not event.meta_pressed:
			var shortcuts := {KEY_B:"paint",KEY_E:"erase",KEY_I:"pick",KEY_G:"fill",KEY_L:"line"}
			if shortcuts.has(event.keycode):
				cancel_gesture(); tool = shortcuts[event.keycode]; tool_changed.emit(tool); accept_event(); return
		if event.keycode == KEY_ESCAPE: _drawing = false; selection = Rect2i(); queue_redraw()
		if event.keycode == KEY_F: fit()
		if event.keycode == KEY_DELETE: selection_op("clear")
		if event.ctrl_pressed and event.keycode == KEY_C: copy_selection()
		if event.ctrl_pressed and event.keycode == KEY_V: paste_selection()

func rgba() -> Array:
	return [ink.r8,ink.g8,ink.b8,ink.a8]

func _finish() -> void:
	_drawing = false
	if blocked or layer_id != _gesture_layer or not is_visible_in_tree(): queue_redraw(); return
	var rect := gesture_rect()
	if tool == "select": selection = rect; selection_changed.emit(rect)
	elif tool in ["rectangle","ellipse"]:
		operation_requested.emit({"op":tool,"layer":layer_id,"rect":[rect.position.x,rect.position.y,rect.size.x,rect.size.y],"color":rgba(),"filled":filled})
	else:
		var points := [[_start.x,_start.y],[_end.x,_end.y]] if tool == "line" else _points.duplicate(true)
		operation_requested.emit({"op":"paint","layer":layer_id,"points":points,"color":[0,0,0,0] if tool == "erase" else rgba(),"size":brush_size})
	queue_redraw()

func selection_rect() -> Array:
	return [selection.position.x,selection.position.y,selection.size.x,selection.size.y] if selection.has_area() else [0,0,int(document.get("width",1)),int(document.get("height",1))]

func selection_op(kind: String, axis: String = "x") -> void:
	if blocked or document.is_empty(): return
	var operation := {"op":kind,"layer":layer_id,"rect":selection_rect()}
	if kind == "crop": operation.erase("layer")
	if kind == "flip": operation["axis"] = axis
	operation_requested.emit(operation)

func copy_selection() -> void:
	if document.is_empty(): return
	var rect := selection_rect()
	for item in document["layers"]:
		if item["id"] == layer_id:
			var image := Image.create_from_data(int(document["width"]),int(document["height"]),false,Image.FORMAT_RGBA8,Marshalls.base64_to_raw(item["pixels"]))
			clipboard = image.get_region(Rect2i(rect[0],rect[1],rect[2],rect[3]))

func paste_selection() -> void:
	if blocked or clipboard == null or document.is_empty(): return
	var at := selection.position if selection.has_area() else Vector2i.ZERO
	operation_requested.emit({"op":"paste","layer":layer_id,"at":[at.x,at.y],"width":clipboard.get_width(),"height":clipboard.get_height(),"pixels":Marshalls.raw_to_base64(clipboard.get_data())})
