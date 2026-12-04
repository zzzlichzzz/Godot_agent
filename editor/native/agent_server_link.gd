@tool
extends Node
# agent_server_link.gd — вся связь панели с локальным сервером (v16).
# Здесь живут: очередь запросов /chats/*, /sites/*, /browser/status,
# различие «сервер занят» / «сервер не запущен», автозапуск
# godot_agent_server.exe (с кулдауном от лишних окон), ожидание старта
# и повтор отложенного действия пользователя.
#
# Панель (agent_panel.gd) общается с этим узлом только так:
#   request(kind, extra)              — отправить запрос серверу;
#   is_inflight()                     — идёт ли сейчас запрос;
# сигналы:
#   chats_response(kind, json, extra) — успешный ответ (весь UI рисует панель);
#   link_status(text, kind)           — статус/ошибка/успех (панель -> _notify);
#   show_loading_requested(text)      — показать экран загрузки;
#   hide_loading_requested()          — скрыть экран загрузки, если показан.

signal chats_response(kind: String, json: Dictionary, extra: Dictionary)
signal link_status(text: String, kind: String)
signal show_loading_requested(text: String)
signal hide_loading_requested()
signal server_state_changed(running: bool)
signal server_launch_completed(result: Dictionary)
# Ответ по «быстрому» каналу. Он не встаёт в очередь основных запросов:
# живой ввод и прогресс идут во время длинного /chat и обязаны долететь.
signal short_response(id: String, result: int, code: int, headers: PackedStringArray,
		body: PackedByteArray)

# Адрес, токен и заголовки живут в AgentServer. Здесь только имена
# маршрутов и сам транспорт (очередь, таймаут, автозапуск).
const CHATS_LIST_URL = AgentServer.URL_CHATS_LIST
const CHATS_NEW_URL = AgentServer.URL_CHATS_NEW
const CHATS_OPEN_URL = AgentServer.URL_CHATS_OPEN
# Смена модели у УЖЕ открытого чата по ключу. Отдельный адрес от /chats/new
# намеренно: там создаётся новый чат с пустой историей, а здесь переписка как
# раз сохраняется — в этом весь смысл действия.
const CHATS_MODEL_URL = AgentServer.URL_CHATS_MODEL
const CHATS_RENAME_URL = AgentServer.URL_CHATS_RENAME
const CHATS_DELETE_URL = AgentServer.URL_CHATS_DELETE
const SITES_LIST_URL = AgentServer.URL_SITES_LIST
const BROWSER_STATUS_URL = AgentServer.URL_BROWSER_STATUS
const MINILICH_STATUS_URL = AgentServer.URL_MINILICH_STATUS
const MINILICH_SET_URL = AgentServer.URL_MINILICH_SET
const MINILICH_GITHUB_URL = AgentServer.URL_MINILICH_GITHUB_FETCH
# Работа по ключу API: список провайдеров, сохранение настроек, список моделей
# и проверка подключения.
const API_PROVIDERS_URL = AgentServer.URL_API_PROVIDERS
const API_SET_URL = AgentServer.URL_API_SETTINGS_SET
const API_MODELS_URL = AgentServer.URL_API_MODELS_REFRESH
# Обход провайдеров за списками моделей: у одного провайдера список тянет
# API_MODELS_URL по кнопке, а этот адрес обновляет сразу всех, кого можно
# спросить без участия человека, — иначе числа моделей были бы только у тех
# провайдеров, которых пользователь успел открыть руками.
const API_SCAN_URL = AgentServer.URL_API_MODELS_SCAN
const API_TEST_URL = AgentServer.URL_API_TEST
const SERVER_PATH_CACHE := "user://godot_agent_server_path.txt"
# Токен, путь к его файлу и имя заголовка живут в AgentServer — там же,
# где адрес и реестр маршрутов. Здесь сохранены прежние имена: на них
# ссылаются панель и статические проверки обвязки.
const TOKEN_FILE := AgentServer.TOKEN_FILE
const TOKEN_HEADER := AgentServer.TOKEN_HEADER


# Токен создаётся один раз и переживает перезапуск редактора: сервер мог
# уже привязаться к прежнему значению, а смена токена на каждом запуске
# заставляла бы перезапускать и сервер. Сама логика — в AgentServer.
static func project_token() -> String:
	return AgentServer.project_token()


static func json_headers() -> PackedStringArray:
	# Токен здесь обязателен: сам транспорт работает только после привязки
	# сервера к проекту, и запрос без токена сервер отклонит.
	return AgentServer.json_headers(true)

var _http: HTTPRequest = null
var _short_http: HTTPRequest = null
var _short_id: String = ""
var _short_busy: bool = false
var _connect_watch: Timer
var _short_connect_watch: Timer
var _inflight: bool = false
var _queue: Array = []
var _kind: String = ""
var _extra: Dictionary = {}
var _autostart_ok: bool = true
var _server_start_attempted: bool = false
var _server_wait_timer: Timer = null
var _server_wait_left: int = 0
var _retry_after_server: Array = []
var _last_server_launch_msec: int = 0
var _server_start_deadline_msec: int = 0
var _server_launch_result: Dictionary = {}
var _loc = null


func _locale():
	if _loc == null:
		var sc := get_script() as Script
		if sc:
			var lp := sc.resource_path.get_base_dir() + "/agent_locale.gd"
			if FileAccess.file_exists(lp):
				_loc = load(lp)
	return _loc


func _t(key: String) -> String:
	var l = _locale()
	if l:
		return l.t(key)
	return key


func _ready() -> void:
	if _http == null:
		_http = HTTPRequest.new()
		_http.timeout = 180.0
		add_child(_http)
		_http.request_completed.connect(_on_response)
		_connect_watch = _connect_deadline(_http, false)
	if _short_http == null:
		_short_http = HTTPRequest.new()
		# Короткий таймаут: живой ввод и опрос прогресса должны оборваться
		# быстро. Основной канал с его 180 с для них не годится.
		_short_http.timeout = 5.0
		add_child(_short_http)
		_short_http.request_completed.connect(_on_short_response)
		_short_connect_watch = _connect_deadline(_short_http, true)


# On Windows a closed loopback port may stay in STATUS_CONNECTING until the HTTP
# response timeout. Bound only the handshake; a connected server may be busy.
func _connect_deadline(http: HTTPRequest, short_channel: bool) -> Timer:
	var watch := Timer.new()
	watch.one_shot = true
	add_child(watch)
	watch.timeout.connect(func():
		if http.get_http_client_status() != HTTPClient.STATUS_CONNECTING: return
		http.cancel_request()
		if short_channel:
			_on_short_response(HTTPRequest.RESULT_CANT_CONNECT, 0, PackedStringArray(), PackedByteArray())
		else:
			_on_response(HTTPRequest.RESULT_CANT_CONNECT, 0, PackedStringArray(), PackedByteArray()))
	return watch


## Короткий запрос мимо очереди основных. Возвращает false, если такой
## запрос уже идёт: один слот на канал, как и было у отдельных HTTPRequest
## в панели.
func post_now(id: String, url: String, body: String = "{}") -> bool:
	return _send_now(id, url, HTTPClient.METHOD_POST, body)


func get_now(id: String, url: String) -> bool:
	return _send_now(id, url, HTTPClient.METHOD_GET, "")


func is_short_busy() -> bool:
	return _short_busy


func _send_now(id: String, url: String, method: int, body: String) -> bool:
	if _short_http == null:
		return false
	if _short_busy:
		return false
	_short_http.set_http_proxy("", 0)
	var err := OK
	if method == HTTPClient.METHOD_GET:
		err = _short_http.request(url, AgentServer.json_headers(false))
	else:
		err = _short_http.request(url, AgentServer.json_headers(false), method, body)
	if err != OK:
		return false
	_short_id = id
	_short_busy = true
	if id == "health": _short_connect_watch.start(3.0)
	return true


func _on_short_response(result: int, code: int, headers: PackedStringArray,
		body: PackedByteArray) -> void:
	var id := _short_id
	_short_connect_watch.stop()
	_short_id = ""
	_short_busy = false
	report_availability(result, code)
	short_response.emit(id, result, code, headers, body)


# A timeout can mean an occupied server; it isn't proof of a shutdown or a recovery.
func report_availability(result: int, code: int) -> void:
	if code > 0:
		server_state_changed.emit(true)
	elif result in [HTTPRequest.RESULT_CANT_CONNECT, HTTPRequest.RESULT_CONNECTION_ERROR, HTTPRequest.RESULT_NO_RESPONSE]:
		server_state_changed.emit(false)


func is_inflight() -> bool:
	return _inflight


func request(kind: String, extra: Dictionary, allow_autostart: bool = true) -> void:
	if _http == null:
		return
	# На одном HTTPRequest-узле одновременно может идти только один запрос —
	# остальные ставим в очередь, иначе второй падает с ERR_BUSY.
	if _inflight:
		_queue.append({"kind": kind, "extra": extra, "allow_autostart": allow_autostart})
		return
	_fire(kind, extra, allow_autostart)


func _fire(kind: String, extra: Dictionary, allow_autostart: bool = true) -> void:
	if _http == null:
		return
	var body = {
		"user_data_dir": OS.get_user_data_dir(),
		"project_root": ProjectSettings.globalize_path("res://"),
	}
	for k in extra:
		body[k] = extra[k]
	var url := CHATS_LIST_URL
	match kind:
		"new": url = CHATS_NEW_URL
		"open": url = CHATS_OPEN_URL
		"chat_model": url = CHATS_MODEL_URL
		"rename": url = CHATS_RENAME_URL
		"delete": url = CHATS_DELETE_URL
		"sites": url = SITES_LIST_URL
		"status": url = BROWSER_STATUS_URL
		"minilich_status": url = MINILICH_STATUS_URL
		"minilich_set": url = MINILICH_SET_URL
		"minilich_github": url = MINILICH_GITHUB_URL
		"api_providers": url = API_PROVIDERS_URL
		"api_set": url = API_SET_URL
		"api_models": url = API_MODELS_URL
		"api_scan": url = API_SCAN_URL
		"api_test": url = API_TEST_URL
	_kind = kind
	_extra = extra
	_autostart_ok = allow_autostart
	_inflight = true
	_http.set_http_proxy("", 0)
	var err = _http.request(url, json_headers(), HTTPClient.METHOD_POST, JSON.stringify(body))
	if err == OK:
		_connect_watch.start(3.0)
	else:
		_kind = ""
		_inflight = false
		chats_response.emit(kind, {"error": _t("srv_no_response") + " (" + str(err) + ")"}, extra)
		call_deferred("_drain_queue")


func _drain_queue() -> void:
	if _inflight:
		return
	if _queue.is_empty():
		return
	var next = _queue.pop_front()
	_fire(str(next.get("kind", "list")), next.get("extra", {}), bool(next.get("allow_autostart", true)))


func _on_response(result: int, response_code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	_connect_watch.stop()
	var kind := _kind
	var extra := _extra
	var autostart_ok := _autostart_ok
	_kind = ""
	_extra = {}
	_inflight = false
	# HTTP-ошибка означает, что сервер доступен и осознанно отклонил запрос.
	# Передаём ответ панели: ей нужно восстановить draft/resend envelope.
	if result == HTTPRequest.RESULT_SUCCESS and response_code != 200:
		var failure = JSON.parse_string(body.get_string_from_utf8())
		if failure == null or typeof(failure) != TYPE_DICTIONARY:
			failure = {"error": _t("srv_no_response") + " (HTTP " + str(response_code) + ")"}
		server_state_changed.emit(true)
		chats_response.emit(kind, failure, extra)
		call_deferred("_drain_queue")
		return
	if result != HTTPRequest.RESULT_SUCCESS or response_code != 200:
		# Таймаут не доказывает ни остановку, ни восстановление соединения.
		report_availability(result, response_code)
		if kind == "status":
			call_deferred("_drain_queue")
			return
		if kind == "minilich_status" or kind == "minilich_set" or kind == "minilich_github" or kind.begins_with("api_") or kind == "chat_model":
			# Отдельная ветка: клик по галочке или кнопке настроек не должен
			# незаметно пытаться автозапускать вторую копию сервера — важнее
			# сразу показать панели ошибку (раньше это молча уходило в
			# автозапуск, и галочка просто зависала в непонятном состоянии).
			# Настройки API здесь по той же причине: ошибку надо видеть в форме.
			# Смена модели — тоже: у неё есть отказы с кодом 400 (запрос, который
			# панель сформировать не должна), и уводить их в автозапуск значит
			# скрывать от себя же собственную ошибку.
			chats_response.emit(kind, {"error": _t("srv_no_response") + " (HTTP " + str(response_code) + ")"}, extra)
			call_deferred("_drain_queue")
			return
		if result == HTTPRequest.RESULT_TIMEOUT:
			# Сервер жив, но занят долгой операцией (например, открывает
			# страницу в браузере). НЕ запускаем новые копии сервера.
			hide_loading_requested.emit()
			link_status.emit(_t("srv_busy"), "error")
			chats_response.emit(kind, {"error": _t("srv_busy")}, extra)
			call_deferred("_drain_queue")
			return
		if not autostart_ok:
			# Фоновый запрос (авто-обновление списка чатов/сайтов при открытии панели).
			# Не запускаем сервер просто от того, что открылся Godot — только по
			# реальному действию пользователя (новый/открытый чат, отправка сообщения).
			chats_response.emit(kind, {"error": _t("srv_no_response")}, extra)
			call_deferred("_drain_queue")
			return
		if kind == "new" or kind == "open":
			# Запоминаем действие пользователя и повторим его после запуска сервера.
			_retry_after_server = [{"kind": kind, "extra": extra}]
		_maybe_autostart_server()
		call_deferred("_drain_queue")
		return
	var json = JSON.parse_string(body.get_string_from_utf8())
	if json == null or typeof(json) != TYPE_DICTIONARY:
		chats_response.emit(kind, {"error": "Сервер вернул повреждённый JSON."}, extra)
		call_deferred("_drain_queue")
		return
	server_state_changed.emit(true)
	chats_response.emit(kind, json, extra)
	_on_server_alive()
	# Панель синхронно обработала response signal и обновила chat id; только
	# теперь можно запускать следующий queued navigation request.
	call_deferred("_drain_queue")


# ---------------------------------------------------------------------------
# Автозапуск сервера и ожидание его готовности.
# ---------------------------------------------------------------------------

func _maybe_autostart_server() -> void:
	if _server_wait_left > 0:
		link_status.emit(_t("srv_wait_boot"), "status")
		return
	if _server_start_deadline_msec > Time.get_ticks_msec() or (_last_server_launch_msec > 0 and Time.get_ticks_msec() - _last_server_launch_msec < 10000):
		# Отмена экрана не останавливает запущенный процесс. Возвращаемся
		# к той же попытке, не сокращая её бюджет и не запуская второй сервер.
		link_status.emit(_t("srv_wait_boot"), "status")
		_server_wait_left = maxi(1, int(ceil((_server_start_deadline_msec - Time.get_ticks_msec()) / 500.0))) if _server_start_deadline_msec > 0 else 20
		if _server_wait_timer == null:
			_server_wait_timer = Timer.new()
			_server_wait_timer.wait_time = 0.5
			_server_wait_timer.one_shot = false
			add_child(_server_wait_timer)
			_server_wait_timer.timeout.connect(_on_server_wait_tick)
		_server_wait_timer.start()
		return
	_server_start_attempted = true
	show_loading_requested.emit(_t("srv_search"))
	link_status.emit(_t("srv_search"), "status")
	var t0 := Time.get_ticks_msec()
	if not _launch_server_process():
		hide_loading_requested.emit()
		link_status.emit(_t("srv_not_found"), "error")
		_emit_retry_failures(_t("srv_not_found"))
		return
	print("[agent] Поиск и запуск сервера занял %d мс" % (Time.get_ticks_msec() - t0))
	show_loading_requested.emit(_t("srv_start"))
	_last_server_launch_msec = Time.get_ticks_msec()
	_server_start_deadline_msec = _last_server_launch_msec + 110000
	link_status.emit(_t("srv_start"), "status")
	# 220 тиков по 0.5 с = 110 с ожидания. Раньше бюджет был 40 с — на медленных
	# машинах (антивирус сканирует распакованный onefile-exe, холодный старт
	# браузера внутри сервера) реальный старт занимал больше минуты, и бюджет
	# заканчивался раньше, чем exe успевал поднять порт — панель показывала ложную
	# ошибку запуска, хотя сервер всё равно бы поднялся через несколько секунд.
	_server_wait_left = 220
	if _server_wait_timer == null:
		_server_wait_timer = Timer.new()
		_server_wait_timer.wait_time = 0.5
		_server_wait_timer.one_shot = false
		add_child(_server_wait_timer)
		_server_wait_timer.timeout.connect(_on_server_wait_tick)
	_server_wait_timer.start()


func _on_server_wait_tick() -> void:
	if _server_wait_left <= 0:
		if _server_wait_timer: _server_wait_timer.stop()
		_server_start_attempted = false  # разрешаем новую попытку запуска следующим кликом
		_last_server_launch_msec = 0
		_server_start_deadline_msec = 0
		hide_loading_requested.emit()
		link_status.emit(_t("srv_fail"), "error")
		_emit_retry_failures(_t("srv_fail"))
		return
	_server_wait_left -= 1
	link_status.emit(_t("srv_connecting_n") % int(ceil(_server_wait_left * 0.5)), "status")
	if _inflight:
		return
	request("list", {})


func _on_server_alive() -> void:
	# Любой успешный ответ сервера: если ждали запуска — сообщаем, обновляем
	# списки чатов/сайтов и повторяем отложенное действие пользователя.
	if _server_wait_left > 0:
		_server_wait_left = 0
		_server_start_deadline_msec = 0
		if _server_wait_timer:
			_server_wait_timer.stop()
		_server_start_attempted = false
		link_status.emit(_t("srv_alive"), "success")
		if _last_server_launch_msec > 0:
			print("[agent] Сервер ответил через %d мс после запуска exe" % (Time.get_ticks_msec() - _last_server_launch_msec))
		request("sites", {})
		request("list", {})
		var pending: Array = _retry_after_server
		_retry_after_server = []
		var replayed := false
		for r in pending:
			if typeof(r) != TYPE_DICTIONARY:
				continue
			var rk := str(r.get("kind", ""))
			if rk != "":
				replayed = true
				link_status.emit(_t("replay_action"), "status")
				request(rk, r.get("extra", {}))
		if not replayed:
			hide_loading_requested.emit()


func _emit_retry_failures(message: String) -> void:
	var pending: Array = _retry_after_server
	_retry_after_server = []
	for item in pending:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var kind := str(item.get("kind", ""))
		if kind != "":
			chats_response.emit(kind, {"error": message}, item.get("extra", {}))


# ---------------------------------------------------------------------------
# Поиск и запуск godot_agent_server.exe (или python main.py).
# ---------------------------------------------------------------------------

func find_server_exe_path() -> String:
	# Ищет exe сервера БЕЗ запуска — те же шаги, что у _launch_server_process.
	var link_file: String = get_script().resource_path.get_base_dir() + "/server_path.txt"
	if FileAccess.file_exists(link_file):
		var lf := FileAccess.open(link_file, FileAccess.READ)
		if lf != null:
			var manual := lf.get_as_text().strip_edges()
			lf.close()
			if manual != "" and FileAccess.file_exists(manual):
				return manual
	var cached := _prefer_onedir(_load_cached_server_path())
	if cached != "" and FileAccess.file_exists(cached):
		return cached
	var priority_paths: Array = [
		ProjectSettings.globalize_path("res://addons/godot_agent/editor/native/python/dist/godot_agent_server/godot_agent_server.exe"),
		ProjectSettings.globalize_path("res://addons/godot_agent/python/dist/godot_agent_server/godot_agent_server.exe"),
		ProjectSettings.globalize_path("res://addons/godot_agent/editor/native/python/dist/godot_agent_server.exe"),
		ProjectSettings.globalize_path("res://addons/godot_agent/python/dist/godot_agent_server.exe"),
	]
	for pth in priority_paths:
		if FileAccess.file_exists(String(pth)):
			return String(pth)
	var addons_root := ProjectSettings.globalize_path("res://addons")
	var exe := _prefer_onedir(_find_server_file(addons_root, "godot_agent_server.exe", 0))
	if exe != "":
		return exe
	var project_root := ProjectSettings.globalize_path("res://")
	for n in ["dist/godot_agent_server/godot_agent_server.exe", "python/dist/godot_agent_server/godot_agent_server.exe", "godot_agent_server.exe", "server/godot_agent_server.exe", "dist/godot_agent_server.exe", "python/dist/godot_agent_server.exe"]:
		var p: String = project_root.path_join(String(n))
		if FileAccess.file_exists(p):
			return p
	return ""


func open_server_folder() -> String:
	# Открывает проводник на папке с exe сервера (в Godot 4.2+ файл будет
	# сразу выделен). Возвращает найденный путь или "".
	var exe := find_server_exe_path()
	if exe == "":
		return ""
	if OS.has_method("shell_show_in_file_manager"):
		# Вызов через call(), чтобы скрипт парсился и на Godot < 4.2.
		OS.call("shell_show_in_file_manager", exe, true)
	else:
		OS.shell_open(exe.get_base_dir())
	return exe


func _load_cached_server_path() -> String:
	# Запомненный ранее успешный путь к exe (если раньше нашли его только после полного поиска по addons/).
	if not FileAccess.file_exists(SERVER_PATH_CACHE):
		return ""
	var f := FileAccess.open(SERVER_PATH_CACHE, FileAccess.READ)
	if f == null:
		return ""
	var p := f.get_as_text().strip_edges()
	f.close()
	return p


func _save_cached_server_path(path: String) -> void:
	var f := FileAccess.open(SERVER_PATH_CACHE, FileAccess.WRITE)
	if f == null:
		return
	f.store_string(path)
	f.close()


func _prefer_onedir(path: String) -> String:
	# Если рядом со старым одиночным exe появилась быстрая onedir-сборка —
	# запускаем её: старый onefile распаковывается при КАЖДОМ старте 10-30 с.
	if path == "" or not path.ends_with("godot_agent_server.exe"):
		return path
	var candidate := path.get_base_dir().path_join("godot_agent_server/godot_agent_server.exe")
	if FileAccess.file_exists(candidate):
		return candidate
	return path


func _launch_server_process() -> bool:
	_server_launch_result = {}
	var candidates := _server_launch_candidates()
	if not candidates.is_empty():
		return _start_server_launch(candidates)
	if not _use_python_fallback():
		return false
	# Keep the existing Python fallback boundary; packaged server executables use
	# the managed background worker below.
	var addons_root := ProjectSettings.globalize_path("res://addons")
	var project_root := ProjectSettings.globalize_path("res://")
	var py_path := _find_server_file(addons_root, "main.py", 0)
	if py_path == "":
		for n2 in ["python/main.py", "server/main.py", "main.py"]:
			var p2: String = project_root.path_join(String(n2))
			if FileAccess.file_exists(p2):
				py_path = p2
				break
	if py_path != "":
		for interp in ["python", "py"]:
			var pid3 := _spawn_server(interp, [py_path])
			if pid3 > 0:
				print("[agent] Запустил сервер: " + str(interp) + " " + py_path)
				return true
	return false


func _server_launch_candidates() -> Array:
	var candidates: Array = []
	# -1) A user-selected server_path.txt remains first in the existing order.
	var link_file: String = get_script().resource_path.get_base_dir() + "/server_path.txt"
	if FileAccess.file_exists(link_file):
		var lf := FileAccess.open(link_file, FileAccess.READ)
		if lf != null:
			var manual := lf.get_as_text().strip_edges()
			lf.close()
			if manual != "" and FileAccess.file_exists(manual):
				candidates.append({"executable": manual, "args": PackedStringArray(), "cached": false, "source": "server_path.txt"})
			elif manual != "":
				print("[agent] server_path.txt указывает на несуществующий файл: " + manual)
	# 0) A previously successful path, then the same known installation paths.
	var cached := _prefer_onedir(_load_cached_server_path())
	if cached != "" and FileAccess.file_exists(cached):
		candidates.append({"executable": cached, "args": PackedStringArray(), "cached": true, "source": "cached path"})
	var priority_paths: Array = [
		ProjectSettings.globalize_path("res://addons/godot_agent/editor/native/python/dist/godot_agent_server/godot_agent_server.exe"),
		ProjectSettings.globalize_path("res://addons/godot_agent/python/dist/godot_agent_server/godot_agent_server.exe"),
		ProjectSettings.globalize_path("res://addons/godot_agent/editor/native/python/dist/godot_agent_server.exe"),
		ProjectSettings.globalize_path("res://addons/godot_agent/python/dist/godot_agent_server.exe"),
	]
	for pth in priority_paths:
		if FileAccess.file_exists(String(pth)):
			candidates.append({"executable": String(pth), "args": PackedStringArray(), "cached": true, "source": "addon distribution"})
	var addons_root := ProjectSettings.globalize_path("res://addons")
	var exe := _prefer_onedir(_find_server_file(addons_root, "godot_agent_server.exe", 0))
	if exe != "":
		candidates.append({"executable": exe, "args": PackedStringArray(), "cached": true, "source": "addons search"})
	var project_root := ProjectSettings.globalize_path("res://")
	for n in ["dist/godot_agent_server/godot_agent_server.exe", "python/dist/godot_agent_server/godot_agent_server.exe", "godot_agent_server.exe", "server/godot_agent_server.exe", "dist/godot_agent_server.exe", "python/dist/godot_agent_server.exe"]:
		var p: String = project_root.path_join(String(n))
		if FileAccess.file_exists(p):
			candidates.append({"executable": p, "args": PackedStringArray(), "cached": true, "source": "project root"})
	return candidates


func _use_python_fallback() -> bool:
	return true


func _start_server_launch(candidates: Array) -> bool:
	var root := get_tree().root
	var worker = root.get_node_or_null("_GodotAgentServerLaunch")
	if worker != null and not worker.is_busy():
		root.remove_child(worker)
		worker.queue_free()
		worker = null
	if worker == null:
		var script_path: String = get_script().resource_path.get_base_dir().path_join("agent_server_launch.gd")
		var worker_script := load(script_path) as Script
		if worker_script == null:
			return false
		worker = worker_script.new()
		worker.name = "_GodotAgentServerLaunch"
		root.add_child(worker)
	if not worker.completed.is_connected(_on_server_launch_completed):
		worker.completed.connect(_on_server_launch_completed)
	if worker.is_busy():
		return true
	if worker.start(candidates, OS.get_executable_path()):
		return true
	root.remove_child(worker)
	worker.queue_free()
	return false


func _on_server_launch_completed(result: Dictionary) -> void:
	_server_launch_result = result
	server_launch_completed.emit(result)
	var pid := int(result.get("pid", 0))
	if pid > 0:
		print("[agent] Запуск сервера в фоновом потоке: %s (%d мс)" % [str(result.get("source", "")), int(result.get("elapsed_ms", 0))])
		return
	for failure in result.get("failures", []):
		print("[agent] Не удалось запустить сервер (%s): %s" % [str(failure.get("source", "")), str(failure.get("path", ""))])
	if _server_wait_left <= 0:
		return
	_server_wait_left = 0
	if _server_wait_timer: _server_wait_timer.stop()
	_server_start_attempted = false
	_server_start_deadline_msec = _last_server_launch_msec + 10000
	hide_loading_requested.emit()
	link_status.emit(_t("srv_not_found"), "error")
	_emit_retry_failures(_t("srv_not_found"))


## Запускает сервер и запоминает его PID.
##
## PID нужен обновлению (agent_updater.gd): перед перезаписью файлов оно
## гасит сервер, и «погасить» обязано означать ИМЕННО свой процесс. Раньше
## там стоял taskkill /IM godot_agent_server.exe — он убивал серверы всех
## открытых проектов, включая чужой редактор.
func _spawn_server(executable: String, args: Array = []) -> int:
	var inherited := OS.has_environment("GODOT_AGENT_GODOT_BIN")
	var previous := OS.get_environment("GODOT_AGENT_GODOT_BIN")
	OS.set_environment("GODOT_AGENT_GODOT_BIN", OS.get_executable_path())
	var pid := OS.create_process(executable, args, true)
	if inherited: OS.set_environment("GODOT_AGENT_GODOT_BIN", previous)
	else: OS.unset_environment("GODOT_AGENT_GODOT_BIN")
	if pid > 0:
		AgentServer.save_server_pid(pid)
	return pid


func _find_server_file(dir_path: String, file_name: String, depth: int) -> String:
	# Рекурсивный поиск файла (пропускаем скрытые папки, __pycache__ и build).
	if depth > 6:
		return ""
	var dir := DirAccess.open(dir_path)
	if dir == null:
		return ""
	var subdirs: Array = []
	dir.list_dir_begin()
	var entry := dir.get_next()
	while entry != "":
		if dir.current_is_dir():
			if not entry.begins_with(".") and entry != "__pycache__" and entry != "build":
				subdirs.append(dir_path + "/" + entry)
		elif entry == file_name:
			dir.list_dir_end()
			return dir_path + "/" + entry
		entry = dir.get_next()
	dir.list_dir_end()
	for sd in subdirs:
		var found := _find_server_file(String(sd), file_name, depth + 1)
		if found != "":
			return found
	return ""
