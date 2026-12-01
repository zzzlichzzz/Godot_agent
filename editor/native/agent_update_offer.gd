@tool
extends ConfirmationDialog
## Optional UI only: opening this offer never downloads or installs anything.

signal review_requested(info: Dictionary)
signal preference_error

const PREFERENCES_FILE := "user://godot_agent_update_preferences.cfg"
const Locale = preload("agent_locale.gd")
const ThemeStyle = preload("agent_theme.gd")
var _info: Dictionary = {}
var _server_running := false
var _shown_versions: Dictionary = {}
var _message: Label
var _never: CheckBox


func _ready() -> void:
	exclusive = false
	min_size = Vector2i(ThemeStyle.px(480), ThemeStyle.px(230))
	var box := VBoxContainer.new()
	ThemeStyle.style_dialog(self, box)
	_message = Label.new()
	_message.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_message.custom_minimum_size.x = ThemeStyle.px(420)
	_message.size.x = _message.custom_minimum_size.x
	box.add_child(_message)
	_never = CheckBox.new()
	_never.text = Locale.t("update_offer_never")
	box.add_child(_never)
	confirmed.connect(func():
		_store_choice()
		review_requested.emit(_info.duplicate(true)))
	canceled.connect(_store_choice)


func automatic_enabled() -> bool:
	if not FileAccess.file_exists(PREFERENCES_FILE):
		return true
	var config := ConfigFile.new()
	if config.load(PREFERENCES_FILE) != OK:
		return false
	var value = config.get_value("updates", "automatic_offer", true)
	return typeof(value) == TYPE_BOOL and value


func set_automatic_enabled(enabled: bool) -> Error:
	var config := ConfigFile.new()
	config.load(PREFERENCES_FILE)
	config.set_value("updates", "automatic_offer", enabled)
	var error := config.save(PREFERENCES_FILE)
	if error != OK:
		preference_error.emit()
	elif not enabled:
		hide()
	return error


func _store_choice() -> void:
	if _never.button_pressed:
		set_automatic_enabled(false)


func set_release(info: Dictionary) -> void:
	_info = info.duplicate(true)
	_maybe_offer()


func set_server_running(running: bool) -> void:
	_server_running = running
	_maybe_offer()


func mark_reviewed(info: Dictionary) -> void:
	_shown_versions[str(info.get("version", ""))] = true
	hide()


func _maybe_offer() -> void:
	var version := str(_info.get("version", ""))
	if (not _server_running or not _info.get("has_update", false) or version == ""
			or _shown_versions.has(version) or not automatic_enabled()):
		return
	_shown_versions[version] = true
	title = Locale.t("update_offer_title")
	ok_button_text = Locale.t("update_offer_review")
	cancel_button_text = Locale.t("update_offer_later")
	_message.text = Locale.t("update_offer_body") % version
	_never.set_pressed_no_signal(false)
	popup_centered()
	call_deferred("reset_size")
	call_deferred("move_to_center")
