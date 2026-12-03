@tool
extends HTTPRequest
## A bounded transport primitive that can finish after its UI owner exits.
var _url: String
var _headers: PackedStringArray
var _payload: String

static func send(root: Node, url: String, headers: PackedStringArray, payload: Dictionary) -> void:
	var script: Script = load("res://addons/godot_agent/editor/native/modeling/detached_request.gd")
	var outgoing = script.new()
	outgoing._url = url
	outgoing._headers = headers
	outgoing._payload = JSON.stringify(payload)
	outgoing.timeout = 2.0
	root.add_child.call_deferred(outgoing)

func _ready() -> void:
	request_completed.connect(func(_result,_status,_headers_value,_body): queue_free())
	if request(_url,_headers,HTTPClient.METHOD_POST,_payload) != OK: queue_free()
