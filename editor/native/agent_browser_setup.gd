@tool
extends ConfirmationDialog
## The installer is independent of the HTTP server and of the panel's server PID.

const Launcher = preload("linux_setup_process.gd")
const ThemeStyle = preload("agent_theme.gd")
const PACKAGES := {"mint22": "chromium", "debian": "chromium chromium-driver"}
const CHECK_PLAN := {21: "mint22", 22: "debian"}
const CHECK_NOTE := {20: "browser_setup_ready", 23: "browser_setup_custom", 24: "browser_setup_distro", 25: "browser_setup_tools", 26: "browser_setup_flatpak"}
var _panel: Node
var _plan := ""
var _kind := ""
var _extra := {}
var _pid := -1
var _checking := false
var _dismissed := false
var _timer := Timer.new()
var replay: Array = []

func _ready() -> void:
	add_child(_timer)
	_timer.wait_time = 0.4
	_timer.timeout.connect(_poll)
	dialog_hide_on_ok = false
	dialog_autowrap = true
	min_size = Vector2i(ThemeStyle.px(380), 0)
	ThemeStyle.style_dialog(self)
	confirmed.connect(_confirm)
	canceled.connect(_cancel)

func _cancel() -> void:
	_dismissed = true
	_plan = ""
	_kind = ""
	_extra = {}

func check_packages(panel: Node) -> void:
	if visible: return
	_panel = panel
	_dismissed = false
	_kind = ""
	_extra = {}
	if _pid > 0: # Reopen the progress of an already running check or installation.
		popup_centered()
		return
	_plan = ""
	_checking = true
	title = panel._t("browser_setup_title")
	dialog_text = panel._t("browser_setup_checking")
	get_ok_button().hide()
	get_cancel_button().text = panel._t("browser_setup_close")
	popup_centered()
	_pid = Launcher.check_packages()
	if _pid <= 0: _finish(-1)
	else: _timer.start()

func offer(panel: Node, setup: Dictionary, kind: String, extra: Dictionary) -> void:
	if _pid > 0 or visible: return
	var plan := str(setup.get("id", ""))
	if not PACKAGES.has(plan): return
	_panel = panel
	_dismissed = false
	_kind = kind
	_extra = extra.duplicate(true)
	title = panel._t("browser_setup_title")
	_show_offer(plan)
	popup_centered()

func _show_offer(plan: String) -> void:
	_plan = plan
	dialog_text = _panel._t("browser_setup_offer") % PACKAGES[plan]
	get_ok_button().text = _panel._t("browser_setup_install")
	get_ok_button().show()
	get_ok_button().disabled = false
	get_cancel_button().text = _panel._t("browser_setup_cancel")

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
	dialog_text = _panel._t("browser_setup_installing" if _kind == "" else "browser_setup_working")
	get_cancel_button().text = _panel._t("browser_setup_close")
	_timer.start()

func _poll() -> void:
	var code := OS.get_process_exit_code(_pid)
	if code != -1: _finish(code)

func _finish(code: int) -> void:
	_timer.stop()
	_pid = -1
	if _checking:
		_checking = false
		if _dismissed or not visible: return
		if CHECK_PLAN.has(code): _show_offer(CHECK_PLAN[code])
		else: dialog_text = _panel._t(CHECK_NOTE.get(code, "browser_setup_update"))
		return
	if _dismissed or not visible: return
	hide()
	if code != 0:
		_panel._notify(_panel._t("browser_setup_canceled" if code == 126 else "browser_setup_failed"), "status" if code == 126 else "error")
		return
	if _kind == "":
		_panel._notify(_panel._t("browser_setup_installed"), "success")
		return
	replay = [_kind, _extra]
	_panel._show_start_ui()
	_panel._start_screen.show_loading(_panel._t("connecting"))
	_panel._request_chats(_kind, _extra)
