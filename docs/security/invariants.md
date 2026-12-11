# Инварианты безопасности (SEC-01…)

Каждая строка — обещание с проверкой. `P` — проверяется автоматически (`tools/security_audit.py`
или тест), `T` — тестом в `tests/py/security/`, `R` — ревью (временная мера, подлежит
автоматизации). Общие запреты ниже дополняются узкими разрешениями для конкретных адаптеров, перечисленными после таблицы. [Снимок до очистки](https://github.com/zzzlichzzz/Godot_agent/blob/e0e0758bd58da147c0f8eca818fde26f3514fcca/docs/security/invariants.md) хранит протоколы приёмки и номера старых ADR.

| ID | Инвариант | Проверка |
|---|---|---|
| SEC-01 | В `python/` нет `os.system`, `eval`, `exec`, `pickle`, `marshal` | P: `security_audit` (запрещённые вызовы) |
| SEC-02 | Сеть (`socket`, `urllib`, `http.client`, `requests`) только в `python/substrate/llm/` | P: `security_audit` (импорты) |
| SEC-03 | Слушающий сокет: HTTP-канал — только `python/channels/http/`, мост редактора — `editor/` (GDScript), оба на `127.0.0.1`; порт моста случайный, токен в каждом кадре, второй слушающий сокет запрещён (ADR-0007). Non-listening B-1 probe не слушатель: допускается только AST-доказанный exclusive bind127.0.0.1:9222 в facade, закрытый with до Popen; alias/escape/listen/иной адрес или порт не получают исключение | P: `security_audit` (расположение + адрес) + T: кадр без токена → отказ и закрытие; `test_sec03_nonlistening_probe.py` |
| SEC-04 | Запуск процессов — только `python/substrate/engine/`; `shell=True` запрещён | P: `security_audit` |
| SEC-05 | В `editor/` и `runtime/` нет `OS.execute`, `OS.shell_open`, `OS.create_process`, `OS.kill` | P: `security_audit` (GDScript) |
| SEC-06 | В репозитории нет секретов (шаблоны `sk-…`, `AIza…`, `ghp_…`, `Bearer …`, `-----BEGIN … PRIVATE KEY-----`) | P: `security_audit` (секреты), исключены `docs/` и `contract/errors.json` |
| SEC-07 | `.gitignore` исключает `.env`, `*.key`, `secrets*`, `reports/`, `python/build/`, `python/dist/` | P: `security_audit` |
| SEC-08 | Список разрешённых хостов — данные (`contract/network_allow.json`); кода со «своим» хостом нет | P: `security_audit` + T: запрос к чужому хосту → `denied` |
| SEC-09 | Приватные и metadata-адреса запрещены всегда (`127.*`, `10.*`, `192.168.*`, `172.16-31.*`, `169.254.*`, `*.local`) | T: SSRF-набор |
| SEC-10 | HTTP: обязательный токен; чужой `Origin`/`Host` → `denied`; тело больше лимита → отказ | T: `tests/py/security/` |
| SEC-11 | Запись только через воронку: `apply` без `plan_id`/`digest` невозможен; `preview` не меняет файлы (хеши до/после) | T: воронка (ADR-0005) |
| SEC-12 | `PathPolicy`: выход за корень проекта и `user://godot_agent/` невозможен (`..`, абсолютный путь, симлинк, junction, UNC, регистр, юникод) | T: `path_policy` набор |
| SEC-13 | Секреты не попадают в логи, ошибки, отчёты `selfcheck` и корпус (редакция по шаблонам) | T: прогон с фейковым ключом → в выводе нет ключа |
| SEC-14 | Команды из данных не выполняются: «отравленный» файл проекта с инструкцией не меняет ход вызова | T: prompt-injection набор |
| SEC-15 | Автоподтверждение записи читается только из настроек пользователя; флаг из содержимого проекта игнорируется | T: инъекция флага |
| SEC-16 | Обновление: zip-slip невозможен (пути нормализуются, выход за корень → отказ), код из архива не исполняется, применение только по подтверждению | T: `tests/py/security/test_addon_update_store.py`; владелец `deployment.updates`, [ADR-0104](../adr/0104-addon-release-updates.md) |
| SEC-17 | Домен не делает HTTP: у инструментов нет возможности «сходить по URL» (если появится — только allow-list + лимиты) | P: `security_audit` + R |
| SEC-18 | Лимиты на объём: размер файла чтения, число результатов, размер тела, время операции — есть и проверяются | T: лимиты (R-06/R-18) |
| SEC-19 | Браузерная ветка правит только `visibilityState`/`hidden` и только у сайтов, где ответ читается из DOM; `hasFocus`, `toString`, `navigator.*` не подменяются | P: `security_audit` (запрещённые техники + D30 literal site flags) + T: `test_sec19_site_flags.py` + R: ревью спуф-скрипта |
| SEC-20 | Chrome запускается обычным процессом, selenium только подключается (`debuggerAddress`); `--enable-automation`/`--headless` запрещены; `navigator.webdriver` остаётся `false` и не подменяется; `needs_visibility_spoof` не поднимается с `false` | P: `security_audit` (сверка с `contract/browser_stealth.json`, D30 AST для multiline flags) + T: `test_sec19_site_flags.py` |
| SEC-21 | Создание и удаление файлов проекта выполняет только общая WAL-воронка: `create` требует отсутствующую цель, `delete` — обычный файл с точным raw sha256; каталог не удаляется, а rollback/recovery возвращает дерево побайтово | T: `tests/py/security/test_split_apply_write.py` + C.20 integration |
| SEC-22 | C.22 transfer проверяет оба endpoint до эффекта; addons case-insensitive и agent-tree запрещены даже с flags, project.godot нельзя переносить, root plugin.cfg можно; move/dir_case/replace_raw только через общую WAL-воронку, durable EFFECT_INTENT до эффекта и RECEIPT до следующего, raw-byte rollback/recovery не трогает чужую правку | T: `tests/py/security/test_file_refactor_write.py` + C.22 integration |
| SEC-23 | C.23 prepare-only: target и dependency проходят одинаковую module-local resolved-identity/casefold политику до подготовки; addons/**, .agent_history, project.godot и escape запрещены независимо от регистра/trusted flags; root plugin.cfg допускается только read-dependency. Реальный fs containment обязателен, generic guards неизменны и остаются вторым барьером. Нет apply, файловых эффектов, transformed/raw bytes или absolute paths в публичном ответе; trusted addon edits не портированы. C.24 отдельно утверждает write/transformer boundary | T: `tests/py/security/test_resource_ops_policy.py` + C.23 integration/corpus |
| SEC-24 | C.24 D18/D19: BOM отказ invalid_input/load_failed без эффекта; target и все dependencies сохраняют SEC-23 resolved/casefold/real containment до WAL, повторное raw-чтение проверяет policy до IO; resource bytes только pure span transformer и существующая replace_raw WAL-воронка, raw SHA guard/stale repeat apply, one step per target, reverse raw compensation, чужая poststate не перезаписывается; public bytes/abs нет. R-06 cohesion area допускает только warning (8000,8400], >8400 error во всех areas без feature/per-file исключений; остальные hard limits неизменны | T: новые `tests/py/security/test_resource_apply_security.py`, `tests/py/integration/test_resource_ops_apply.py`, `tests/py/integration/test_resource_ops_apply_safety.py`, `tests/py/formats/test_resource_transform.py`, `tests/py/contract/test_resource_ops_area_limits.py`, `tests/py/contract/test_resource_write_client.py`; R-22 mutations |

### SEC-API1 — ограниченная передача справочника API

`/project/update_api_cache` остаётся аутентифицированным non-control POST:
Origin/Host, project/profile identity и запрет повышения политики неизменны.
Общий HTTP-лимит — 1 000 000 байт. Альтернативный `classes_gzip_base64` допускает
до 900 000 символов base64 и ровно один законченный gzip frame с результатом
не более 8 MiB. Усечение, хвост/второй frame, смесь со старым `classes`, неверный
UTF-8, duplicate keys, non-finite numbers и превышение глубины strict WireJSON
отклоняются до сохранения. Старый небольшой словарь совместим. Справочник
сохраняется существующим атомарным external-profile writer, не в проект.
Проверки: `tests/py/security/test_api_cache_transfer.py`,
`tests/py/live/test_api_cache_dock.py`.

### SEC-READ1 — свежесть стабильного read-индекса

Стабильная идентичность снимка библиотекаря разделена по проекту, политике
addons/self-edit, пути addon и набору суффиксов. Перед каждым ответом изменения
проверяются по SHA256 реальных байтов нового ограниченного Godot-read снимка,
а не только размеру/mtime. Затем существующий native-индекс получает точечные
changed/deleted; отсутствие или порча индекса вызывает полное построение.
Неизменённый mtime переносится только на byte-identical приватный файл.
Снимок удаляется и при ошибке; байты проекта между вызовами не остаются.
Остальные потребители сохраняют content-addressed режим и прежние лимиты.
Проверки: `tests/py/context/test_librarian_freshness.py`,
`tests/py/security/test_librarian_index_views.py`.

### SEC-GRAPHICS1 — изолированное пиксельное рабочее пространство

Пиксельные команды `graphics_workspace` меняют приватное восстановление вне игры. Его
process-local scope выдаёт только фиксированный аутентифицированный native-route
после проверки physical project digest. Scope моделирования, поля JSON,
инструкции в имени и provider/MCP-вызов его не заменяют; scope снимается при ошибке.
Полная project/chat/document/session identity, свежая revision и одноразовый
request ID проверяются общим владельцем. Пакет атомарен на копии; история и
RGBA/PNG/слои ограничены до выделения больших данных. Intent fsync предшествует
checkpoint; recovery не затрагивает проект и не подменяет corrupt state пустым.
Генераторы — только фиксированные shader presets, не произвольный код из проекта.
Файловые действия формируют только ограниченный source/PNG/Sprite2D/material bundle
через общую WAL-воронку. Полный byte-preview проверяется до решения native UI;
включённая по умолчанию галочка может дать его без повторного вопроса, но лишь
при неизменных identity/revision/порте/поколении разрешения (ADR-0118).
Приватная история рисования не является файловым rollback.
Проверки: `tests/py/security/test_graphics_workspace_security.py`,
`tests/py/security/test_graphics_binary_security.py`,
`tests/py/integration/test_graphics_sessions.py`, `test_graphics_publication.py`,
`python/modules/graphics/editor/tests/test_history.py`, `test_pixels.py`,
`tests/py/live/test_graphics_roundtrip.py` (реальный установленный EXE/Godot).

### SEC-GRAPHICS-AI — поэтапные черновики и отдельное разрешение пикселей

`graphics_skill` лишь читает инструкции; не выдаёт право рисовать, передавать
изображение или писать файлы. `graphics_ai` требует отдельный process-local scope,
полную identity, точного получателя и серверный ticket/draft. Browser/API получает
индексированный пиксельный текст только после одноразового native-согласия; MCP
получает PNG только после согласия конкретному живому lease-соединению. Файловая
галочка, обычное чтение, JSON-одобрение и scope моделирования этого не заменяют.
Смена чата/получателя/revision, отмена, истечение 300 секунд или отзыв запрещают
новые команды; поздний ответ провайдера не исполняется. MCP резервирует последний
из 32 уникальных запросов для offer/reject; ошибки тоже расходуют бюджет, точный
повтор не расходует его снова. WAL фиксирует резервирование до исполнения.

Черновик не меняет рабочий документ до ready/offer. Разрешены только собственные
слои этапов, ограниченные маски, роли и палитры; каждый переход требует просмотра
всех тайлов текущей revision. Готовый результат проверяет исходный digest/revision
и применяется одной обычной Undo-записью. Приватное восстановление не разрешает
project IO; публикация остаётся отдельной существующей файловой воронкой.
Проверки: `tests/py/security/test_graphics_ai_security.py`,
`tests/py/integration/test_graphics_ai.py`, `test_graphics_mcp.py`,
`test_graphics_turn.py`, `test_graphics_consent.py`,
`python/modules/graphics/editor/tests/test_workflow.py`.

Общий private WAL создаёт уникальный staging-файл эксклюзивно в том же каталоге,
fsync выполняется до atomic replace. Предыдущий `.tmp` не переоткрывается,
не перезаписывается и не удаляется от имени нового сохранения. Постоянный отказ
доступа не маскируется retry. Регрессия Windows delete-pending имени и сохранности
чужого staging: `tests/py/integration/test_workspace_atomic.py`.

### SEC-ANIMATION — отдельная покадровая authority и файловая публикация

`graphics_animation` требует отдельный project-bound process-local manual scope;
static Graphics/Modeling, MCP, CLI и поля JSON его не выдают. Приватные документы,
drafts, leases и WAL находятся в namespace `graphics_animation`. До файлового
preview/решения общая `publication.files` не меняет игру. Source, PNG atlas,
SpriteFrames и AnimatedSprite2D — одна ограниченная транзакция; stale confirm,
partial failure, repeat и postimage-conflict не обходятся. Откат файлов не требует
неизменности текущего рабочего рисунка и не откатывает его историю.

`graphics_animation_ai` получает только выбранную анимацию по отдельному native
согласию точному живому MCP-соединению: состав кадров/RGBA/палитра/длительности,
получатель и контроль дальнейшей передачи показаны до одобрения. 32 уникальные
команды/300 секунд, последняя зарезервирована для offer/reject, без продления.
Обычное чтение инструкций, файловый переключатель и JSON не являются согласием.
Expiry/revoke/disconnect/cancellation и смена исходника запрещают новые эффекты.
Каждый текущий кадр должен быть просмотрен до offer; onion — только presentation.
Offer — одна history-запись; recovery доказывает исходный replace receipt, а не
только сходство байтов. Обязательная обратная связь модели не означает приёмку.
Проверки: `tests/py/security/test_animation_security.py`,
`tests/py/integration/test_animation_mcp.py`, `test_animation_publication.py`,
`python/modules/graphics/animation/tests/`; реальные native/package gates отдельно.

### SEC-MODEL2 — ручное рабочее пространство

Геометрические действия `modeling_workspace` (`effects=write`) меняют только
приватный checkpoint вне игры; файловая публикация отдельно подчиняется SEC-MODEL3.
Перед каждым вызовом нужен
process-local manual scope от аутентифицированного native-маршрута, не поле JSON.
Model loop/MCP/direct tools call его не получают; маршрут жёстко выбирает один
зарегистрированный инструмент и использует общий dispatcher. Scope снимается и
при исключении. Identity project/chat/model/session и expected revision проверяет
общий владелец; старый клиент/reopen не получают force. Полный пакет валидируется
на копии, intent fsync предшествует checkpoint, повтор не создаёт второй undo.
Recovery сверяет digests и сообщает corrupt/conflict, а не создаёт пустую модель.
Dirty close без явного discard запрещён. Имена — данные, ID — не файловые пути.
Проверки: `tests/py/security/test_modeling_workspace_security.py`,
`tests/py/integration/test_modeling_workspace.py`.

### SEC-MODEL3 — исходник и экспорт через общую файловую воронку

`modeling_workspace` open/publish-действия доступны только в том же manual scope.
Core валидирует исходник до mesh allocation; `modeling_scene` принимает data-only
DTO, использует отдельный пустой Godot-проект и allowlist встроенных классов.
ResourceSaver пишет только фиксированный scratch-файл, никогда игру. Нет script,
autoload, загрузки внешних ресурсов, входных executable paths или Python-write fallback.
Версия 2 допускает строго проверенные ссылки на проектные PNG; изолированный
сериализатор сохраняет внешнюю Texture2D-ссылку, не открывая игру и не исполняя ресурс.
Политика пути проверяется до сериализатора. Пара UTF-8 source+scene с лимитом
каждого не выше существующего READ_TEXT_MAX_BYTES — один неизменяемый план;
включены все mkdir/preimages/digests и постранично доступные полные before/after.
Внутренний `file_publication` принадлежит `publication.files`, использует общий
funnel/WAL/backups/project lock, а не второй executor. USER_CONFIRMED требует
native-решения (в том числе по ограниченной галочке ADR-0118), digest и неизменённой
session/revision/source. Данные, имена и
provider output не создают scope/consent. Отказ не пишет игру. TTL от PREPARED
не продлевается чтением/дописью WAL. Повтор COMMITTED возвращает старую квитанцию,
не выполняя create/replace снова. Intent существует до эффекта; частичный сбой
и restart обслуживает существующий recovery. Apply/rollback при чужой правке
возвращают конфликт и сохраняют байты, новые каталоги удаляются лишь по receipts.
Проверки: `tests/py/security/test_modeling_publication_security.py`,
`tests/py/integration/test_modeling_publication.py`,
`tests/py/live/test_modeling_export.py` (реальный Godot, отдельная live-проверка).

### SEC-LOCK1 — гибель процесса не даёт права отбирать чужой лок

Общий FileLock удерживает системную cross-process аренду до конца apply/rollback.
PID и время в маркере — диагностика, не полномочие на удаление. Только под
системной арендой допустим атомарный перехват маркера нового протокола; legacy,
повреждённый/будущий маркер остаётся конфликтом. Чужой release ничего не удаляет,
удаление диагностического маркера не снимает аренду живого владельца. После
гибели нового владельца ядро освобождает аренду, recovery проходит прежний WAL
с проверками pre/postimage, без force и повторного неподтверждённого apply.
См. [ADR-0114](../adr/0114-crash-safe-project-lock.md).
Проверки: `tests/py/security/test_project_lock_security.py` и отдельный реальный
Windows/Godot/EXE `tests/py/live/test_modeling_publication_crash.py`.

### SEC-MODEL6 — явная компиляция статических групп

Опция `merge_groups` доступна только доверенному ручному `publish_prepare`, не даёт AI
прав на файловую запись и входит в неизменяемую identity/replay плана. Повтор request ID
с другим выбором — конфликт. Исходный `.gamodel.json` сохраняется без изменения;
компилятор объединяет только прямые видимые непрозрачные примитивы явно выбранной
группы. Вложенные подвижные группы, скрытые и прозрачные детали остаются отдельными.
Выбор действует на один экспорт, не скрыто на последующие сохранения. Нативный
«Экспорт статики…» всегда показывает полный preview даже при обычной autosave-permission.
Eligibility читается только через доверенный `publish_groups`; это не подтверждение
записи. Recovered PREPARED без совпадающей identity/source доступен для просмотра,
но не подтверждения. «Переподготовить» сохраняет явные path/groups в новом плане
с новым request ID и полным preview; запрет подтверждения старой authority остаётся.
DTO 2 сериализуется в пустом изолированном Godot-проекте: строгие поля, уникальные
source IDs и соответствующие counts/группы, ограниченные индексы/массивы/координаты;
бюджет примитива не повышается. Нет скриптов, открытия ресурсов проекта, Boolean/weld
или прямого файлового fallback. Подтверждение, WAL, конфликт и точный откат остаются
общими с SEC-MODEL3. Регрессии: `test_modeling_static_export_security.py`,
`test_modeling_static_export.py`, `test_modeling_static_publication.py`.

### SEC-MODEL7 — условная квалификация и ручное предложение ремонта

`modeling.safety` — внутренний чистый сервис, не публичный инструмент и не право
изменять документ. `safety_report`/`safety_repair_prepare` доступны только прежнему
process-local manual scope; JSON, имя детали, ответ модели и MCP не создают его.
Отчёт привязан к каноническому source digest, identity/revision и явному полному
диапазону движения. `document_valid`, условное `qualified/unsafe/unverified` и
подтверждение реального рендера — разные результаты. Неизвестные предпосылки,
неподдержанное движение, неполный анализ и исчерпанный бюджет не означают успех.
Скрытые детали не исключаются из математического анализа. Снимки углов не
подменяют доказательство непрерывного диапазона; численный зазор не задаётся
произвольным epsilon. Профиль и непроверенные предпосылки описаны в ADR-0123.

Ремонт не принимает отчёт, операции или approval от клиента: сервер заново
квалифицирует текущий исходник и адресованную пару. Допустимо только предложение
обычного мирового перемещения явно выбранного меньшего незаблокированного декора
по нормали опорной детали. Прочие детали защищены; кандидат отдельно проверяется.
Подготовка меняет только изолированный приватный draft через прежний durable store,
не рабочую модель, её историю или файлы. Принятие — прежняя source-bound decision
воронка с отдельным preview/согласием, конфликтом, идемпотентностью и одним Undo.
После принятия выполняется новая квалификация всей модели, не обещание результата.
Локальный отчёт/preview автоматически не передаются AI/MCP.

Опция безопасной публикации выключена по умолчанию. Если задан `safety_request`,
сервер проверяет его **до** компилятора, сериализатора и подготовки файлового плана.
Сейчас `renderer_evidence=not_attested`: даже условно `qualified` не открывает этот
gate. Нет клиентского флага аттестации, доверия к тексту отчёта или fallback на обычную
запись при отказе. Без этой опции обычная публикация сохраняет SEC-MODEL3/6 и не
объявляется безопасной для рендера. Изменение native-параметров проверки/поколения
разрешения инвалидирует уже открытый preview; отмена не пишет проект.
Проверки: `tests/py/security/test_modeling_safety_workspace_security.py`,
`tests/py/integration/test_modeling_safety_workspace.py`,
`python/modules/modeling/safety/tests/`,
`tests/py/live/test_modeling_safety_native.py` (реальные Godot/EXE).

### SEC-MODEL8 — готовый просмотр не создаёт полномочий

`include_preview` — только boolean в прежнем manual `publish_prepare`. Omission
равен `false`; native Modeling явно предлагает включённую настройку с отключением,
Graphics её не передаёт. Выход `model_previews/<model_id>/preview.tscn` — фиксированный
экранированный шаблон, ссылающийся только на same-plan сцену и поставляемый обычный
runtime `editor/runtime/model_preview.gd`, не модельный код и не `@tool`. Имя/ID/путь
не становятся секциями сцены или executable paths. Prepare не загружает wrapper
и не исполняет ресурсы игры. Настройки проекта, Input Map, main scene, исходная
геометрия и клипы не меняются. Список клипов не создаёт новые анимации.
Совпадение derived preview с same-plan сценой, включая варианты регистра,
отклоняется до сериализации/журнала: выход не может подменить собственную модель.

Опция входит в owner/replay/digest/reprepare и native permission generation:
изменение настройки до решения отменяет публикацию. Все файлы и полные before/after
проходят прежние preview/SHA/TTL/native consent/WAL/conflict/receipt-owned rollback.
Просмотр не принимает и не извлекает AI draft, не является renderer attestation
или гарантией отсутствия z-fighting. Отключение не удаляет прежний просмотр.
Диагностика разных исходных граней внутри mesh не меняет геометрию и делит прежние
fail-closed бюджеты с междетальной проверкой; одинаковый element ID не разрешает
неявный ремонт. См. [ADR-0129](../adr/0129-model-preview-and-surface-layers.md).
Проверки: `tests/py/security/test_modeling_preview_security.py`,
`tests/py/integration/test_modeling_preview.py`,
`python/modules/modeling/editor/tests/test_surface_layers.py`,
`tests/py/live/test_modeling_preview.py`, native publication/static probes.

### SEC-MODEL1 — внутреннее геометрическое ядро

`modeling.editor` не регистрирует публичных инструментов, не пишет проект,
не выполняет имена/поля как команды и не предоставляет согласие на публикацию.
Операции только над изолированной копией; недопустимые поля/ID отклоняются,
блокировка потомка защищает и от изменения transform родителя через `set`.
Schema-5 topology operators address stable source component IDs; schema-6 rigid
clips address stable element IDs and require explicit animation-field scope. Both
honor locked ancestors, enforce bounded source/render/key budgets and generated-ID
collision checks, then pass full document validation before a detached copy can be
published. Clips additionally require rigid composed bases, exact fields, bounded
times/quaternions and complete target scope; the native serializer validates them
again as data and never executes project scripts. Any failure leaves the caller's
document unchanged. These operations grant neither filesystem effects nor consent. Проверка:
`tests/py/security/test_modeling_core_security.py`,
`tests/py/integration/test_modeling_editable_mesh.py` и
`tests/py/integration/test_modeling_core_activation.py`. Приватные Session/Draft
ещё не являются durable workspace или разрешением на файловые эффекты.

## Как это встроено в работу

SEC-04/05 ([ADR-0103](../adr/0103-linux-browser-packages.md)): только явная кнопка дока запускает фиксированный режим `--install-browser-deps` отдельным процессом. Системный исполнитель заново выбирает разрешённый пакет по `/etc/os-release`; HTTP не запускает установку. Аргументы APT заданы кодом, сторонний `PATH` и `APT_CONFIG` не передаются, удаление пакетов запрещено. Тест: `tests/py/security/test_linux_browser_packages.py`.

Режим `--check-browser-deps` возвращает только код состояния. Для проверки версий он может вызвать системные `/usr/bin/chromium` и `/usr/bin/chromedriver` с `--version`; привилегии и установка не запрашиваются.

SEC-05/16 (ADR-0104): фоновая подготовка update helper допускает только проверенную
пару `agent_updater.gd` + `agent_update_launch.gd`: exact SHA256 обоих файлов и
byte-offset каждого OS-эффекта. Worker копирует установленный executable во
внешний job, запускает прежний фиксированный argv и при отмене check/prepare
останавливает только только что созданного ребёнка. Одобренный apply не отменяется;
код из ZIP не запускается, согласие/preview/digest не обходятся. Проверки:
`test_background_update_sites.py`, `test_addon_update_store.py`, реальный dock
`test_update_launch_lifecycle.py` и `test_plugin_startup.py`.

SEC-16 ([ADR-0118](../adr/0118-update-progress-and-runtime-exclusion.md)):
`progress.json` — ограниченные данные отображения, не команда/согласие.
Скачивание публикует только проверенные SHA256 байты; ошибка/таймаут удаляет
временный файл, сохраняя прежний архив. После подтверждения остановка HTTP
асинхронна и требует authenticated `ok:true`; ответ не заменяет проверку выхода.
HTTP/MCP/CLI держат shared kernel lease своей установки, apply/rollback — exclusive;
занятость поставляемого executable дополнительно проверяется до WAL/первой записи.
На Linux это write-open без создания/truncate/write, с `O_NOFOLLOW` и неблокирующим
дескриптором; только `ETXTBSY` означает ожидание runtime. Обход `/proc` не требуется,
остальные ошибки открытия запрещают операцию, а не дают разрешение на замену.
Новый runtime не стартует под exclusive, падение освобождает lease. Чужие процессы
и PID из файлов не останавливаются. Проверки: `test_update_streaming.py`,
`test_update_runtime_lease.py`, `test_update_linux_preflight.py`, `test_runtime_installation_lease.py`,
`test_update_progress.py`, `test_bundled_mcp_update.py`, `test_installed_server_start.py`.

Для запуска packaged chat server действует отдельная парная SEC-05/16-проверка:
только точные SHA256 `agent_server_link.gd` и `agent_server_launch.gd` совместно
разрешают их проверенные byte-offset OS-вызовов. Worker выполняет `OS.create_process`
с фиксированными аргументами и явно переданным путём Godot, а положительный PID
записывается владельцем на editor thread. Он не отменяет и не останавливает сервер
при закрытии dock. Поиск кандидата остаётся синхронным; Python fallback сохраняет
отдельный прежний путь запуска. Проверки: `test_background_server_launch_sites.py`,
`test_server_launch_lifecycle.py`, `test_server_launch_responsiveness.py` и
`test_installed_server_start.py`.

SEC-13/D125: отдельный журнал диагностики ходов хранит только числовые метрики,
закрытый тип хода и исход; при разрешённом чтении — имя инструмента из списка
и до пяти меток результата, например `directory` или `empty`. Для Arena допустимы счётчики POST потока, число вариантов, локальные оценки и закрытые метки выбора A/B. В нём нет текста, путей, URL, chat/ticket ID или
параметров инструмента. Только ограниченная история во внешнем профиле, без
отправки по сети. Проверка: `test_panel_turn_timings.py`.
Для receipt-summary разрешена только одна локальная `summary_result` из восьми
закрытых меток: ok, destination_changed, parse_error, action_rejected, incomplete,
empty, provider_error, cancelled. Она не содержит ответа модели или текста ошибки.

Дополнение SEC-11/D119: типизированный `assistant_plan.operations` готовит тот же
immutable preview, что и `assistant_plan.action`. Смешанный или неизвестный
вариант, обход через `write_apply` и закрытые целевые пути не дают записи.
Тест: `tests/py/security/test_typed_file_preview.py`.

Дополнение SEC-24 (C.25, D20/D21): регистрация internal service не расширяет
публичный периметр: tree `TOOLS=()`, без fictitious contributes/capability;
public tool без call и отсутствующий required port по-прежнему изолированно denied.
Проверки: `tests/py/security/test_project_text_registration.py` и
`tests/py/contract/test_project_text_tree_registration.py`. Чтение/новый list_entries
не обходят и не выдают symlink/junction pointer; проверка типа до обхода,
real containment/casefold policy до чтения, сырые байты не меняются. Native
WinError1314 требует `pytest.skip("symlink unsupported: WinError 1314")`, это
не покрытие разрешённых symlink-сценариев. Все прежние C.24 части SEC-24 сохранены.

- `python tools/security_audit.py` — статическая часть; входит в `selfcheck` (R-18).
- `tests/py/security/` — атакующие тесты; пополняются вместе с механикой.
- До добавления инструмента с `effects != read` запишите его инвариант и добавьте регрессионный тест в `tests/py/security/`.
- Новый инвариант добавляется при появлении новой поверхности (браузер, git-операции,
  сеть, установка плагинов), а не «после инцидента».

### SEC-MCP1 — явный локальный контекст MCP

[ADR-0134](../adr/0134-opt-in-mcp-editor-context.md): доступ только при настройке
обоих локальных процессов, в отдельной области того же проекта. Нет нового
сокета, автоматической отправки или использования старого снимка. Короткоживущий
обмен ограничен по времени/размеру, для сцен действует `PathPolicy`. Для метаданных
единственный фиксированный файл читается ограниченно через Godot после ответа
редактора; наружу — результат точного совпадения одного `res://`-пути, не байты
или другие ссылки. Встроенный чат не может делегировать себе прямой доступ.
Проверки: `tests/py/live/test_mcp_local_editor.py` и
`test_mcp_editor_context_stays_out_of_agent_model_reads` в `tests/py/transfer_t1/test_turn.py`.

### SEC-MCP2 — отдельный компилятор и вставка ссылки на сцену

[ADR-0133](../adr/0133-mcp-remaining-godot-capabilities.md): `verify` не запускает
проект. Отдельный адаптер в `substrate/engine/` требует opt-in, абсолютный путь
к Godot и явный `headless`. Фиксированный argv, один изолированный `.gd` без
ресурсных загрузок при компиляции и статической инициализации, ограниченный ответ
и остановка только запущенного проверкой процесса. Старые SEC-03/04/D64 pins
не меняются. `instantiate_scene` использует прежний изолированный overlay,
проверку путей, снимок зависимостей и воронку SEC-11. Цикл или изменение
зависимости до подтверждения не даёт записать сцену. Проверки:
`test_verify_headless_checks_gd_without_running_it` и
`test_packed_scene_preview_guard_confirm_and_rollback` в `tests/py/live/test_mcp_feedback.py`.

## Чего здесь нет намеренно

- Антивирусных обещаний и проверки «на вирусы»: проверяется поведение агента, а не
  содержимое диска.
- Шифрования журнала правок: он не содержит секретов, а ключ пришлось бы хранить рядом.
- Песочницы ОС: процесс и так под учёткой пользователя; песочница (AppContainer,
  job objects) — возможное улучшение, но не замена инвариантам.


## SEC-03/SEC-04 — запуск headless-проверки

Разрешение относится только к закреплённой реализации. Проверка: `tests/py/security/test_headless_process_pin.py`.
- SEC-03/D62: один конкретный byte-offset subprocess.run в exact verification/headless path,
  настоящий одиночный bare top-level import subprocess; argv List строк/str(Name) и
  только уточнённого пользователем str(Attribute(Name(proc), pid)); без shell/kwargs spread,
  kwargs Constant либо subprocess.DEVNULL/PIPE. Это timeout termination owned-child,
  не listener и не освобождение файла. Другие run/bind/listen/HTTPServer и parse errors red;
  B-1 и его условия не меняются; snippets не запускаются, bind/listen не выполняются.
- SEC-04/D63: ровно один top-level bare import subprocess в том же exact path;
  alias/from/multi/duplicate/nested/neighbor verification запрещены. shell=True запрещён
  везде; PROC_ALLOWED неизменен, blanket verification exemption отсутствует.
- D64: exact python/agent_headless_validator.gd 1701 B/799ec9e26f43f65a… LF39/CRLF0;
  native primitive только ResourceLoader/owned overlay result/quit, без OS launcher,
  бизнес-логики или изменения _MEIPASS. Проверки default/explicit + byte-pin обязательны.


### SEC-J1 — проверка предложения не даёт права записи

Старые функции apply/materialize/sync — приватный эталон, а не публичные инструменты. Проверяющий модуль не может обходить штатную воронку записи.

Project bytes/metadata/dirs/links не меняются, candidate actions остаются inert data. Data/history/API/index storage только вне проекта внутри profile; guard до активации, shared lock, finally restoration на return/Exception/BaseException. Raw parser sample sink временно no-op только в JudgeRead; native parser неизменён. Tests: test_judge_read_boundaries.py, test_judge_parser_privacy.py, judge_j1/test_adapter.py/test_binding.py, contract/test_judge_disabled.py;14 critical final killed/0survivors, four actual CLI no-write proofs. SEC03/B-1/PROC_ALLOWED/SEC06/browser spoof/NN/HTTP не расширены.
### SEC-RN1 — ограниченная нормализация имени чтения (2026-12-01)

Явное имя read-предложения допускает только однозначную локальную нормализацию по ADR-0105. Зарегистрированные инструменты, write-имена, вложенные операции и немаркированные примеры не переосмысливаются. Аргументы, schema/path/limit checks и согласие пользователя остаются обязательными; исправление имени само не читает файлы и не делает IO. Лимит — 64 ASCII-символа, закрытый список чтений и 128 записей кэша только имён. Проверка: `tests/py/security/test_read_name_tolerance.py`, `tests/py/panel_tf/test_read_name_tolerance.py`.

### SEC-K1 — публичный read-only chat (2026-11-20)

Явный native READ allowlist + проверка реального registry.effects перед dispatch;
write/plan/exec/recursive chat не выполняются и получают объяснение. Публичная
диагностика оборачивается только app.call; judge получает native STRING.
ChatGateway активирует bindings только внутри send под shared librarian lock;
50aliases unchanged, ключи/history/cache только внутри external state profile,
realpath guard до IO. ENV/cache/parser-sample hook восстанавливаются даже при
Exception/BaseException и ошибке самого финального redacted logger.
`tests/py/security/test_chat_boundaries.py` genuine2 RED→3 same-ID GREEN (masking
case был GREEN уже в RED); native mask/redact неизменён. Gateway12 tests, bounded
loop/public29, CLI8; реальных provider calls/нового listen/spoof/exec нет.

### SEC-T1-WRITE — specification before new write tools

`assistant_plan/turn` никогда не применяют проектные байты; returned model action
не является approval. `assistant_confirm` требует отдельный boolean approved,
immutable preview TTL, exact digest и project/policy; rejected/replayed/stale/
foreign plans закрыты. Generic WAL marker `requires_confirmation=true` требует
USER_CONFIRMED с тем же digest даже при прямом вызове старого write_apply.
Исторические untagged editing plans не меняют семантику. Rollback требует own
assistant plan и receipt; чужая локальная правка не перезаписывается. Windows
ADS/drive colon запрещён до native prepare и повторно в delta compiler; содержимое
файла остаётся данными. Native executors/50 aliases/K1 bytes не меняются.
Тесты: `tests/py/security/test_t1_write_confirmation.py`, новые transfer_t1
write/turn cases и `assistant/write/tests/test_core.py`; no network/credentials.

Frozen onefile policy привязана к стабильному пути установленного аддона из
`sys.executable`, не к одноразовому extraction-каталогу bundled resources.
Source-launch сохраняет прежний `AGENT_DIR`; cache/planner/resource roots не
подменяются. После перезапуска разрешён только прежний явно подтверждённый план
того же проекта, deployment и флагов политики. Смена проекта/deployment/прав,
отсутствие consent и чужая последующая правка по-прежнему блокируют эффекты;
установленный аддон защищён от self-edit даже вне extraction-root.
Тесты: `tests/py/security/test_frozen_policy.py`, настоящий двухпроцессный
`tests/py/live/test_installed_restart_rollback.py` на временном проекте и
собственном ephemeral порту. Старые квитанции с transient policy не переписываются.

### SEC-T1-PACKAGE — очередь не является разрешением записи (ADR-0114)

Смешанный `plan.steps` полностью проходит закрытую проверку операций, лимитов и
путей до первого preview. Очередь, стадия, её predetermined IDs, чат и guards
входят в immutable digest/PREPARED существующего журнала. Каждая стадия проходит
обычную native-подготовку и отдельный confirm/WAL; исходный ответ модели и
COMMITTED предшественника не разрешают запись следующей стадии. `after` принимает
только plan/receipt identity, никогда состав очереди. Проверяются policy/chat,
реальная COMMITTED-квитанция, TTL и точные hashes всего известного footprint.
Продвижение не вызывает модель. Replay может вернуть только тот же pending
preview; skipped no-op не создаёт повторный PREPARED, старая квитанция не закрывает
легитимный более поздний хвост. Отказ/stop/ошибка/конфликт прекращают хвост без
эффектов; stop блокирует и подтверждение уже подготовленного successor.
`ROLLING_BACK/ROLLED_BACK` любой стадии также закрывает хвост, в том числе при
прямом `write_rollback` и последующем побайтовом восстановлении post-state.
Отказ в несуществующей rollback-квитанции не закрывает легитимную очередь.
Смешанный multipart не запрашивает следующую часть и не создаёт preview: нужна
одна полная bounded-коррекция, без снятия whole-package проверки. Ранее
подтверждённые стадии доступны для точного reverse rollback.
Рестарт не применяет ничего автоматически. Старый text-only plan атомарен.
Проверки: `tests/py/security/test_mixed_package_security.py`, реальный HTTP/Godot
`tests/py/panel_tf/test_mixed_action_package.py`, installed onefile отдельно.

## SEC-T1-PARENTS — подтверждённый footprint и receipt-owned каталоги

- Только отсутствующие родители из validated native file deltas становятся
  mkdir Steps; ожидаемая absence и полный список входят в immutable digest.
- Intent до mkdir, directory identity receipt после; проверка matching parent
  receipt до записи и inverse потомка. Никакого второго writer или native apply.
- Для tagged assistant.write также нужен plain proof существующих ancestors
  непосредственно до эффекта. Empty/OSError proof → typed refusal без записи;
  это не ownership receipt, pre-existing parent не удаляется (ADR0082).
- Обратный rmdir только пустого plain каталога с matching device/inode proof;
  чужие/pre-existing/replaced/reparse каталоги не удаляются и не перезаписываются.
- Missing directory receipt блокирует recovery без угадывания владельца и без
  ложного clean rollback. Тест: assistant/write/tests/test_directories.py,
  все пять самостоятельных сценариев и реальный parent-proof mutant;
  tests/py/security/test_t1_parent_ownership.py: foreign clone/filled directory,
  nested move, genuine interrupted recovery и bounded footprint;
  test_t1_parent_plain.py — empty/unavailable existing-parent proof, без новой
  symlink skip или заявления о live junction coverage.
## SEC-T1-LOCAL — local HTTP/MCP boundary (ADR0085)

- SEC-T1-LOCAL-01: HTTP requires external token before dispatch/JSON; Host/Origin
  checked before health; body/object/project/policy bounds fail closed.
- SEC-T1-LOCAL-02: One Agent/B funnel, explicit preview/digest approval; native
  executor/model never authorizes project effects. Stop remains available.
  For MCP text edits the client may execute a user-authorized task in the current
  chat without another human question per diff, but every plan still requires
  exact confirmation/WAL. Project/tool data, model flags and session metadata do
  not grant consent or bypass client permissions. ADR-0117;
  `tests/py/channels_t1/test_mcp_edit_guidance.py`,
  `tests/py/security/test_mcp_request_boundary.py`,
  `tests/py/live/test_mcp_delegated_edits.py` (source and installed EXE).
- SEC-T1-LOCAL-03: Session-scoped native/profile overrides restore in finally;
  accepted aliases and foreign browsers never adopted. No stealth increase.
- SEC-T1-LOCAL-04: Own loopback listener only (panel: port 5000; explicit project/state: allocated port by default); endpoint cleanup proves
  identity and complete raw bytes; finally closes only the session gateway's owned
  facade, never a global foreign browser. No native unowned-orphan killing.
- SEC-T1-LOCAL-05: MCP finite depth64/newline1,000,000; malformed record cannot
  kill next frame. External profile outside project/source before adapters/recovery.
- SEC-T1-LOCAL-06: Two native caps require exact path/full SHA; EOL/sibling changes
  fail. Old global caps remain closed. Tests: tests/py/channels_t1 and
  tests/py/security/test_t1_local_channels.py; no real sockets/provider/browser.

## SEC-T1-OVERLAY — preparation cannot write the real project (ADR0086)

- Fixed absolute configured Godot binary/argv, shell=False, bounded timeout;
  actions cannot choose an executable or become command strings.
- Exclusive external state-owned scratch; no project/source state, reparse
  traversal, foreign adoption/cleanup. Policy before reads/copies.
- No untrusted code in overlay: autoloads/binary resources fail closed.
  Enabled editor plugins with canonical `res://.../plugin.cfg` paths are removed
  before import regardless of their directory (including outside `addons/`).
  No plugin configuration or source is read/copied; project settings changes
  restore the original section bytes. External/traversing/escaped paths remain
  refused. Regression: `tests/py/editor_t1/test_overlay_plugins.py`,
  `tests/py/security/test_t1_overlay_security.py`,
  `tests/py/live/test_scene_plan_plugins.py` (source and installed MCP/EXE).
  [ADR-0113](../adr/0113-isolated-scene-script-references.md) разрешает только
  канонические scene `.gd` ссылки через инертную проекцию интерфейса, с явным
  предупреждением. Исходные скрипты никогда не копируются/исполняются;
   @tool, script inheritance, сложные exports/accessors и scripted `.tres`
   отказывают, когда их требуется загрузить в Godot. Для размещения ссылки на
   `PackedScene` [ADR-0135](../adr/0135-mcp-packed-scene-links.md) допускает снимок
   таких зависимостей без их копирования в overlay: движок видит только
    минимальную сцену-заместитель. [ADR-0136](../adr/0136-mcp-shader-node-reference-isolation.md)
    разрешает `.gdshaderinc` только в незагружаемом снимке и инертные exports
    нативных Node-типов с `null`; прямые типовые `preload`-ссылки разбираются без
     загрузки скрипта или расширения списка входов Godot.
   [ADR-0137](../adr/0137-mcp-repeat-scene-composition.md) сохраняет тот же режим
   для нетронутых простых ссылок в сохранённой сцене; переопределения и связи,
   которым нужно содержимое, не подменяются. После native save сверяются путь,
   UID ресурса и идентичность сохранённых экземпляров. Dependency hashes входят
   в digest/expected; их изменение до confirm — stale_plan без эффекта. У guards
   нет write/rollback.
  Tests: `tests/py/security/test_scene_script_isolation.py`,
   `tests/py/panel_tf/test_scripted_scene_workflow.py`,
    `tests/py/live/test_mcp_feedback.py` (place-only, shader includes, typed Node exports).
  Quoted engine references canonical policy-readable res:// or UID only;
   external/escaped text resource references refused before import. Shader quoted
   references use the same policy; relative shader paths normalize against their
   captured project-relative parent, None/traversal/backslashes denied (ADR0087).
   Relative editor/resource references, escaped settings and executable/config
   suffixes cannot bypass classification; .gdc also denied (ADR0089). Conservative
   scalar/parent-node false refusals are an explicit safety gap, not native parity.
 - Actual native prepare/raw/semantic/dependency proof before execute. Only target
   delta; before bytes reproved; original project unchanged.
- [ADR-0137](../adr/0137-mcp-repeat-scene-composition.md): в detached overlay
   `add_node` временно допускает существующего родителя из локального экземпляра.
   Editable instances ограничены владельцами на пути к родителю; соседние
   экземпляры не меняются. Новый узел принадлежит редактируемой сцене;
    PackedScene roundtrip проверяет его путь, класс и владельца. Разрешение на
    создание локального узла не даёт полномочий другим операциям.
   Live MCP: `tests/py/live/test_mcp_scene_composition.py`.
- [ADR-0138](../adr/0138-mcp-resaved-scenes-and-node-ports.md): неиспользуемые
   `PackedScene` и ссылки на нетронутый корень остаются в guards, не загружая
    исходные скрипты. Привязка `NodePath` меняет только хранимое поле узла в
    detached overlay. Проверяются класс, точный скрипт прямого алиаса и ссылка
    после roundtrip. Граница владения полем описана в ADR-0140.
   `tests/py/live/test_mcp_scene_ports.py` проверяет canary, отказ для
   несовместимой цели, `stale_plan` и сохранность внешней правки при откате.
- [ADR-0115](../adr/0115-control-position-persistence.md): только native
  `Control.position: Vector2` допускается через проверенные float STORAGE offsets
  без READ_ONLY и roundtrip PackedScene в доверенном subclass-адаптере.
  Нулевые anchors, свободная LTR-раскладка вне Container проверяются до setter
  и после всех операций: detached layout не заменяет runtime. Конечные координаты,
   проверенное ownership, прежние ограничения остальных свойств и frozen parent
    обязательны. Проверки: `tests/py/panel_tf/test_control_scene_position.py`,
   `tests/py/security/test_control_position_persistence.py`.
 - [ADR-0139](../adr/0139-node3d-position-persistence.md): в detached adapter
   нативный `Node3D.position: Vector3` меняет только origin сохраняемого
    доступного для записи `transform`. Native roundtrip проверяет transform и
    ссылку на подсцену. Live MCP: `tests/py/live/test_mcp_scene_composition.py`.
 - [ADR-0140](../adr/0140-instance-property-overrides.md): только detached
    `set_node_property` может создать локальное переопределение атрибута
    импортированного узла с проверяемыми владельцами-экземплярами. Класс, путь
    владения, ссылка на подсцену и результат проверяются после roundtrip.
    Источники и соседние экземпляры не получают правок, нельзя сменить скрипт,
    владельца или соединения. Загрузка настоящих зависимостей остаётся строгой;
    их изменение до confirm блокирует запись. Проверки:
    `tests/py/live/test_mcp_instance_property_overrides.py`,
    `tests/py/security/test_scene_script_isolation.py`.
 - Refusals/restoration remain refusals; no stdout/stderr/path leak to clients.
  One B executor/WAL/explicit confirmation only.
- SEC05 permission exact path/full raw SHA/byte positions, inactive references.
  Tests: tests/py/security/test_t1_overlay_security.py,
   tests/py/editor_t1/test_structural_overlay.py and test_native_gd_security.py.

## SEC-TF — подтверждение и состояние HTTP-панели

- All 27 added routes use ProjectAuth before JSON/dispatch; Host/Origin and
  project binding remain strict. HTTP payload cannot elevate startup policy.
- Native approved-only confirmation binds to one pending server plan with
  nonempty exact digest; mismatched IDs/digests fail closed. Exclusion/editor
   proof cannot silently replace that plan. Только пользователь может включить автоматическое согласие для текущего чата; оно не отменяет проверку плана и журнала ([ADR-0099](../adr/0099-chat-action-consent.md)).
- Explicit native refactor `/apply` is a separate button contract: exact prior
  action/options AND still-pending preview identity only, translated to assistant_confirm with immutable server
  plan_id/digest and boolean approval. No native apply/direct write_apply;
  USER_CONFIRMED, existing WAL and receipt remain mandatory.
- Automatic external-move notification cannot authorize writes. Excluded NN,
  unsupported runtime/editor claims and protected addon split edits refuse.
- Shutdown targets only this listener callback. Endpoint cleanup preserves raw
  bytes+identity proof and gateway ownership; no process killing.
- Cache/log markers stay inside guarded external state; no addon cache mirror
  or migration, no credentials/raw log text in evidence.
Tests: `tests/py/panel_tf/`, `tests/py/security/test_panel_tf_security.py`;
auth/digest/direct-WAL mutants required before completion.
- Exe no-arg binding precedes the listener: only its own deployment project and
  plain external Godot userdata; malformed/ambiguous configuration refuses.
  Exclusive token creation preserves native read semantics and never replaces
   an existing panel token. No startup shell or execution of project scripts.
 - Old `/chat/confirm` cannot make a stale native `/apply` approve another chat
    plan. Refactor rejection reports no changed paths or committed entry.
- External cache/log file reads and writes reject reparse/symlink/multi-link
  targets. Native serialization uses an exclusive external stage and exact
  owned-stage/parent proof before replace, never truncates a project hardlink.
  Log marker/native tmp checks precede assistant_turn; refused send keeps its
  prepared report. Native output binding is restored exactly after success or
  failure. Permanent cases: tests/py/security/test_panel_tf_state.py (real
   hardlinks, no new privilege skip). D97 is a guarded IO boundary, not a sandbox.

## SEC-TF6 — keyless model requests (D108, before code)

- HTTP refresh/scan refuse before provider/catalog transport when no provider
  key exists; public-model flags and custom endpoints do not bypass this guard.
- Keyless refusal does not write attempted-model statistics or model/catalog
  caches. Authentication/Host/project guards remain before native dispatch.
- Offline fallback adds metadata only in locked runtime scope, mandatory keys,
  verified=false, no invented live model/price availability; restore identity and
  cache on exceptions. Browser sites/stealth and API253 references stay exact.
Tests: tests/py/panel_tf/test_tf6_models.py, tests/py/llm/test_tf6_fallback.py,
tests/py/security/test_tf6_models_security.py; delivered-byte guard/scope mutants.

## SEC-HTTP-METADATA — сохранённые UI-флаги (ADR-0090)

- Исторический срез ADR-0090: шесть точных POST-путей допускают сохранённые поля
  `allow_addons`/`allow_self_edit` как неавторитетные UI-метаданные: оба поля
  удаляются до dispatch. Права Agent/PathPolicy не изменяются.
- Токен/Host/Origin/JSON/лимит/проект проверяются как прежде; чужой проект
  отвергается и на этих путях. Refresh/scan не обходят SEC-TF6/no_key.
- `/init`, `/chat`, `/tools/call`, preview/apply и неизвестные/похожие пути
  не получают исключения. Новых проектных/сетевых эффектов нет.
Тесты: `tests/py/panel_tf/test_metadata_policy.py`,
`tests/py/security/test_http_metadata_policy.py`; прежний SEC-TF case для
  api_cache_status уточнён ADR-0090, остальные утверждения сохранены.

ADR-0091 ниже расширяет точную таблицу и discarded envelope; прежние шесть
путей/тестов остаются её подмножеством, не отдельной конкурирующей политикой.

## SEC-HTTP-CONTROL — полная служебная обёртка (ADR-0091, до кода)

- Четырнадцать точных project-policy-neutral POST из ADR-0091 удаляют пять
  полей policy до native dispatch. Ни addon identity, ни Agent/PathPolicy,
  ни probable rename не выбираются запросом списка/ключа/переписки.
- Auth/Host/Origin/JSON/лимит/project/userdata binding и no_key неизменны;
  похожие пути и project-sensitive routes по-прежнему не повышают права.
- Settings пишет только прежний api_config во внешнем userdata; обычность
  config/key/cache/temp проверяется до native scope: symlink/reparse/hardlink
  не становится чтением/записью проекта. Сырые ключи не попадают в ответ/лог/проект.
- Нет новой сети/браузерного эффекта, не меняются native/GDScript/контракт.
- Native request activity освобождается в runtime finally только существующим
  thread-owned cleanup; успешный/ошибочный запрос не оставляет navigation lease,
  отказавший запрос не освобождает exchange другого потока.
Тесты: tests/py/panel_tf/test_control_envelope.py,
tests/py/security/test_http_control_envelope.py; synthetic keys, no provider traffic.

## SEC-TF6-CHROME — автоопределение браузера и локаль панели (D111/D112)

- Автоопределение Chrome/Edge на старте HTTP-сервера проверяет только стандартные
  пути бинарников `chrome.exe`/`msedge.exe` и ключ `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe`.
- Доступ к пользовательскому профилю Chrome (`User Data`) и запуск selenium
  в обход `ReadOnlyBrowser` / CDP attach исключены (`SEC-20`).
- Явно заданный валидный `GODOT_AGENT_CHROME_PATH` не перезаписывается; при
  отсутствии/невалидности пути браузерный режим остаётся fail-closed с
  сообщением «Chrome не найден, укажите путь в настройках».
- Исправление `return` в `_locale()`/`_T()` (`editor/native/agent_panel.gd`)
  не затрагивает `agent_entry.gd`, права проекта или HTTP-политику.
Тесты: `tests/py/panel_tf/test_chrome_autodetect.py`,
`tests/py/security/test_chrome_autodetect_security.py`,
`tests/py/panel_tf/test_tf6_d110_models_public.py`,
`tests/py/live/test_panel_locale_live.py`.

## SEC-HTTP-STALE-ENDPOINT — архивация мёртвого endpoint (ADR-0092, до кода)

- Живой процесс или невозможность доказать завершение (`WAIT_TIMEOUT`,
  `WAIT_FAILED`, `ERROR_ACCESS_DENIED`), неполная запись без полного контракта
  `{host, port, pid, session_id}`, битый JSON, невалидный порт/PID, symlink, reparse
  point и hardlink (`st_nlink != 1`) вызывают `FileExistsError` без изменения
  `http_endpoint.json` (`SEC-T1-LOCAL-04`).
- Только обычный, единично-связанный, полный loopback-endpoint заведомо мёртвого
  процесса (`ERROR_INVALID_PARAMETER` / завершившийся процесс, `pid != current`)
  переносится в `http_endpoint.stale-<pid>-<timestamp>.json` с точным сохранением
  исходных байтов до нового эксклюзивного создания `http_endpoint.json`.
- ADR-0095: Windows проверяет `WAIT_OBJECT_0` с правом `SYNCHRONIZE`, не угадывает
  по коду выхода и не сужает невалидный PID к 32 битам.
Тесты: `tests/py/channels_t1/test_stale_endpoint_archive.py`,
`tests/py/channels_t1/test_endpoint_owner.py`,
`tests/py/security/test_http_metadata_policy.py`.

## SEC-HTTP-CHAT-POLICY — чат-панель, живой ввод и политика UI (ADR-0093)

- `_CONTROL_POSTS` в `auth.py` сохраняет строгий список ADR-0091 без расширения:
  `/chat`, `/chat/live_input`, `/chat/stop`, `/chat/rollback/preview`,
  `/server/shutdown`, `/minilich/*`, `/init`, `/tools/call`, `/project/*`,
  `/chat/confirm*`, `/chat/rollback` и неизвестные/похожие пути по-прежнему
  отвечают `403 HTTP cannot elevate startup policy` при передаче
  `allow_addons=True` или `allow_self_edit=True` (`SEC-TF`, `SEC-HTTP-CONTROL`).
- Чтение ключа `prompt` на `/chat`, выбор текущей записи чата (`_selection()`)
  и экземпляра `getattr(module, 'PARSER', module)` в `live_input` не обходят
  `assistant_turn` / `PathPolicy` и не открывают браузерный сайт для `kind == 'api'`.
- Панель GDScript (`D116`) всегда стартует fail-closed (`allow_addons = false`,
  `allow_self_edit = false`), игнорируя прежний `user://godot_agent_policy.txt`,
  и не позволяет включить HTTP-повышение прав через чекбоксы настроек; правка
  трёх `.gd`-файлов подтверждена обратимым SHA-доказательством в `source_inputs.py`.
Тесты: `tests/py/security/test_http_chat_policy.py`,
`tests/py/security/test_panel_tf_security.py`,
`tests/py/panel_tf/test_chat_prompt_and_live_input.py`,
`tests/py/live/test_scene_uids_and_policy_live.py`.
## SEC-HTTP-READ-CONSENT — одноразовое разрешение чтения

Модель не авторизует собственное чтение. До разрешения панель не отправляет
проектные данные модели. Решение относится к одному серверному действию и чату;
просроченное, повторное или чужое решение не исполняет чтение. Серия чтений из
одного ответа модели не создаёт пакетное разрешение: каждое действие получает
отдельный тикет и отдельное решение. Разрешение на чтение не подтверждает
предпросмотр записи.
### SEC-MODEL4: isolated attempts and authority-scoped automatic completion

`modeling_ai` is a dispatcher-registered, bounded write tool only for an
explicitly approved process-local provider/MCP scope. Intermediate attempts are
durable isolated drafts bound to project/chat/session/model and base revision.
Only explicit `draft_offer` automatically applies a finished draft through the
common internal workspace completion owner, as one Undo, under the shared lock.
Scope/selection, identity, exact base, cancellation and expiry are checked before
the effect. Exhaustion never promotes unfinished work. Completion is reserved
durably before application; identical recovery uses the original session receipt
and preserves subsequent manual edits and clean checkpoints without another Undo.
The tool cannot confirm files, execute project code or mint manual authority.
Context-transmission consent remains separate and discloses automatic completion.
An explicit native “Без запросов в этом чате” choice may supply the usual exact
context decisions without repeated dialogs. It is in-memory, bound to the current
chat/working identity/port and pinned per-transport recipient; a changed binding
or recipient stops it. A generation check rejects late prepare/approval results
after the choice changes. It is never enabled by project/model/tool-result data.
Coverage: `test_modeling_ai.py`, `test_modeling_turn.py`,
`test_modeling_completion.py` in `tests/py/integration/` and the security suite.

### SEC-MODEL5: MCP connection metadata is not context consent

The MCP modeling resource discloses only server-generated connection metadata
before a separate native `mcp_prepare`/`mcp_decision`. These workspace actions
require manual authority. JSON, clientInfo, session metadata and a different
connection cannot mint or inherit that authority. The native preview discloses
the exact selected fields/IDs/revision, connection and external-client-controlled
onward transmission; images remain disabled.

The approved grant is bound to project/chat/model/session/source digest and one
live connection, expires after 120 seconds without retry extension, and allows
eight distinct draft commands with a terminal offer/reject slot reserved. Cached
request bodies replay; changed-body reuse conflicts. Interrupted private effects
retry through the same session idempotency owner, never a second executor.
Stale geometry, expiry, revocation and disconnect prevent new draft effects.
MCP context approval is not general manual authority or game-file confirmation.
Per the user's 2026-12-04 policy, explicit completed `draft_offer` auto-applies
through the same workspace owner as the panel loop, without a second model-edit
dialog. Publication retains its own full preview, explicit confirmation and
shared WAL/funnel. Cached receipts may replay after later manual changes; they
do not authorize fresh edits or disclose newly changed context.
While the user-selected current-chat no-prompts mode remains active, the native
UI may prepare/decide a new bounded MCP cycle after expiry. This is a new ticket,
not extension by reads/retries. Revocation, chat/model/port/recipient changes and
closing the UI stop renewal. No recipient change silently inherits the choice;
no images, general file authority or publication consent is added.

ADR-0128 permits an explicit native `continue_previous` prepare only for the last
open draft of that same connection and unchanged identity/context/base. Preview
pins its exact payload/content digests and revision; prepare alone does not change
it or disclose scope. Approval journals a fixed new ticket/deadline as prepared,
CAS-rebinds only draft scope, then activates the grant. Intermediate prepared
records grant no MCP authority. Recovery verifies the original pins or the exact
already-bound content and never extends the first decision's deadline, changes
geometry/intent/history or overwrites later edits. In-flight completion is refused.
Default prepare remains a fresh draft. Continuation uses one existing draft-slot,
not unbounded abandoned drafts; new grants retain 120 seconds/eight commands and
all old-ticket, expiry, revoke, source/field/recipient and publication guards.
Coverage: `test_modeling_mcp_continuation.py` and
`test_modeling_mcp_continuation_security.py`.

Negative coverage: `tests/py/security/test_modeling_mcp_security.py`;
integration/replay/budget coverage: `tests/py/integration/test_modeling_mcp.py`.
Native choice/generation/recipient/chat/identity/port coverage:
`tests/godot/modeling/context_consent.gd` via `test_modeling_native_workspace.py`.
Actual external MCP no-dialog cycles and real-expiry renewal:
`tests/py/live/test_modeling_mcp_native.py` (opt-in, installed EXE and real Godot).
