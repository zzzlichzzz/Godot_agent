extends RefCounted
## Real native UI state checks; no provider/network or mocked acceptance claim.
static func check(screen: Control) -> void:
	var selected := ["chat_a"]
	var original_port: int = screen.client.local_port
	var identity := {"project_id":"project_a","chat_id":"chat_a","session_id":"session_a","model_id":"model_a"}
	var mcp := {"kind":"local_mcp","connection_id":"connection_a","images":false}
	var panel := {"provider":"provider_a","model":"model_a","images":false}
	var consent: Node = screen.consent
	assert(not consent.toggle.button_pressed)
	screen.client.identity = identity.duplicate(true)
	screen.chat_source = func(): return selected[0]
	assert(consent.mode(identity,mcp,"mcp",consent.generation) == "manual")
	consent.toggle.button_pressed = true # One explicit native user choice, not model data.
	var stamp: int = consent.generation
	assert(consent.mode(identity,mcp,"mcp",stamp) == "automatic")
	assert(consent.mode(identity,mcp.duplicate(true),"mcp",stamp) == "automatic")
	assert(consent.renew_mcp(identity,mcp))
	assert(consent.mode(identity,panel,"panel",stamp) == "automatic")
	assert(consent.mode(identity,{"kind":"local_mcp","connection_id":"other"},"mcp",stamp) == "blocked")
	assert(not consent.toggle.button_pressed)
	assert(not consent.renew_mcp(identity,mcp))
	assert(consent.mode(identity,mcp,"mcp",stamp) == "blocked") # Late prepare cannot open a dialog.
	consent.toggle.button_pressed = true
	stamp = consent.generation
	assert(consent.mode(identity,panel,"panel",stamp) == "automatic")
	assert(consent.mode(identity,{"provider":"other","model":"model_a","images":false},"panel",stamp) == "blocked")
	consent.toggle.button_pressed = true
	stamp = consent.generation
	consent.disable()
	assert(consent.mode(identity,panel,"panel",stamp) == "blocked")
	stamp = consent.generation
	consent.toggle.button_pressed = true
	assert(consent.mode(identity,panel,"panel",stamp) == "blocked") # Turning on during prepare does not approve it.
	selected[0] = "chat_b"
	await screen.get_tree().process_frame
	assert(not consent.toggle.button_pressed)
	selected[0] = "chat_a"
	assert(consent.mode(identity,mcp,"mcp",consent.generation) == "manual")
	consent.toggle.button_pressed = true
	screen.client.local_port += 1
	assert(consent.mode(identity,mcp,"mcp",consent.generation) == "blocked")
	screen.client.local_port = original_port
	consent.toggle.button_pressed = true
	screen.client.identity = identity.duplicate(true)
	screen.client.identity["session_id"] = "other_session"
	assert(consent.mode(identity,mcp,"mcp",consent.generation) == "blocked")
	screen.client.identity.clear()
	screen.chat_source = Callable()
	print("MODELING_CONTEXT_NO_PROMPTS_OK")
