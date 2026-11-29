@tool
extends ConfirmationDialog
## The installer is independent of the HTTP server and of the panel's server PID.

const Launcher = preload("linux_setup_process.gd")
var _panel: Node
var _plan := ""
var _kind := ""
var _extra := {}
var _pid := -1
var _timer := Timer.new()
var replay: Array = []

func _ready() -> void:
	add_child(_timer)
	_timer.wait_time = 0.4
	_timer.timeout.connect(_poll)
	dialog_hide_on_ok = false
	confirmed.connect(_confirm)
	canceled.connect(_cancel)

func _cancel() -> void:
	_plan = ""
	_kind = ""

func offer(panel: Node, setup: Dictionary, kind: String, extra: Dictionary) -> void:
	if _pid > 0 or visible: return
	var labels := {"mint22": "chromium", "debian": "chromium chromium-driver"}
	_plan = str(setup.get("id", ""))
	if not labels.has(_plan): return
	_panel = panel
	_kind = kind
	_extra = extra.duplicate(true)
	title = panel._t("browser_setup_title")
	dialog_text = panel._t("browser_setup_offer") % labels[_plan]
	get_ok_button().text = panel._t("browser_setup_install")
	get_ok_button().disabled = false
	get_cancel_button().text = panel._t("browser_setup_cancel")
	popup_centered()

func _confirm() -> void:
	if _pid > 0: return
	if _plan == "":
		hide()
		return
	_pid = Launcher.start(_plan)
	_plan = ""
	if _pid <= 0:
		_finish(1)
		return
	get_ok_button().disabled = true
	dialog_text = _panel._t("browser_setup_working")
	get_cancel_button().text = _panel._t("browser_setup_close")
	_timer.start()

func _poll() -> void:
	var code := OS.get_process_exit_code(_pid)
	if code != -1: _finish(code)

func _finish(code: int) -> void:
	_timer.stop()
	_pid = -1
	if _kind == "" or not visible: return # The user left while APT was working.
	hide()
	if code != 0:
		_panel._notify(_panel._t("browser_setup_canceled" if code == 126 else "browser_setup_failed"), "status" if code == 126 else "error")
		return
	replay = [_kind, _extra]
	_panel._show_start_ui()
	_panel._start_screen.show_loading(_panel._t("connecting"))
	_panel._request_chats(_kind, _extra)
